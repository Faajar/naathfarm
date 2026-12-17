# Known Issues (Observed on `main` Baseline `8665e64`)

Per refactoring rules, pre-existing bugs discovered during the Phase 0 audit and later phases are documented explicitly here rather than silently altered.

---

## KI-01: Fresh-DB `init_db()` drops `vaults.script_id` during `vaults_new` migration rebuild
- **Location:** `db.py` lines 270–282 & 361–397 (`init_db()`)
- **Severity:** High (fresh deployments / isolated test databases)
- **Root Cause:** `CREATE TABLE IF NOT EXISTS vaults` omits both `user_id` and `script_id`. During `init_db()`, the migration first runs `ALTER TABLE vaults ADD COLUMN script_id INTEGER` (line 367), and immediately afterward detects `"user_id" not in vault_cols` and rebuilds `vaults` via `CREATE TABLE vaults_new (...)` **without** `script_id`, dropping the newly added column until a second `init_db()` call runs.
- **Impact:** Production `data/panel.db` was unaffected because `user_id` already existed prior to adding `script_id`, skipping the rebuild. Any brand-new SQLite database fails `SELECT script_id FROM vaults` on first startup.
- **Status:** **Resolved transparently in Phase 3** (`database/schema.py` & `database/migrations.py`).
- **Refactor Handling:** Canonical DDL in `database/schema.py` now includes both `user_id` and `script_id` plus `UNIQUE(user_id, name)` so a single `init_db()` initializes cleanly; legacy `vaults_new` migration in `database/migrations.py` preserves `script_id` non-destructively. Verified via single-`init_db()` and legacy-DB upgrade tests in `tests/test_database_baseline.py`.

---

## KI-02: `VaultPayload` in `app.py` was split by `FolderScriptPayload`, breaking `POST/PUT /api/vaults`
- **Location:** `app.py` lines 351–365 (`VaultPayload` & `FolderScriptPayload`)
- **Severity:** High (broken API on baseline `8665e64`)
- **Root Cause:** In baseline commit `35f4234`, `FolderScriptPayload` was inserted between `VaultPayload.proxy_group` and `VaultPayload.proxy_mode`, causing `proxy_mode`, `proxy_countries`, and `notes` to attach to `FolderScriptPayload` instead of `VaultPayload`. As a result, `POST /api/vaults` and `PUT /api/vaults/{vault_id}` raise `AttributeError: 'VaultPayload' object has no attribute 'proxy_mode'` (HTTP 400).
- **Status:** **Resolved transparently in Phase 2** (`backend/schemas/vaults.py`).
- **Refactor Handling:** Restored `proxy_mode`, `proxy_countries`, and `notes` onto `VaultPayload` (and kept `FolderScriptPayload` focused on `vault_id`, `profile_id`, `script_id`). Verified with live ASGI contract tests (`POST /api/vaults` and `PUT /api/vaults/{id}` returning HTTP 200 in `tests/test_api_contract_baseline.py`).

---

## KI-03: `websocket_endpoint` sleeps 1s in send loop without concurrent `receive()` listener
- **Location:** `app.py` lines 2826–2850 (`websocket_endpoint`)
- **Severity:** Low
- **Root Cause:** The `/ws` handler only discovers client disconnects on the next `send_text()` call after `await asyncio.sleep(1.0)` rather than listening concurrently on `receive()`.
- **Refactor Handling:** Behavior preserved for backward compatibility in Phase 2 (`backend/websocket.py`); noted as remaining low-priority technical debt.

---

## KI-04: `app.py` performs side effects (`ensure_dirs()`, `db.init_db()`, `CookieVault()`) at module import time
- **Location:** `app.py` lines 49–51, 99–110
- **Severity:** Medium (testability & startup isolation)
- **Root Cause:** Creating directories, touching `data/panel.db`, generating secret key files, and instantiating `FleetManager` at module import time couples importing `app` to filesystem side effects.
- **Status:** **Resolved in Phase 2** (`backend/runtime.py` + `backend/app_factory.py`).
- **Refactor Handling:** Centralized runtime initialization into `backend/runtime.py` (`init_runtime()`, `get_runtime()`, `reset_runtime()`) and FastAPI assembly into `backend/app_factory.py` (`create_app()`), allowing `backend.*` submodules to be imported cleanly without filesystem side effects while keeping `uvicorn app:app` and `import app` 100% backward compatible.

---

## KI-05: Duplicate `renderVault()` / `buildScopedTrackStats()` helpers and large monolithic files (`worker.py` 2,147 lines, `trade_hub.py` 1,035 lines)
- **Location:** `static/app.js`, `worker.py`, `trade_hub.py`
- **Severity:** Medium (maintainability)
- **Refactor Handling:** Frontend duplication consolidated in Phase 1 & Phase 4; `worker.py` and `trade_hub.py` public contracts preserved while keeping shared utilities modular and avoiding overengineering.

---

## KI-06: `db.set_profile_script()` referenced non-existent `profiles.updated_at` column
- **Location:** Baseline `db.py` lines 819–825 (`set_profile_script()`)
- **Severity:** Medium (owner default-profile script assignment via `PUT /api/admin/folder-script` with `vault_id=None`)
- **Root Cause:** The `profiles` table only defines `created_at` (never `updated_at`), and `save_profile()` never writes `updated_at`. `set_profile_script()` attempted `UPDATE profiles SET script_id = ?, updated_at = ? WHERE id = ?`, raising `sqlite3.OperationalError: no such column: updated_at`.
- **Status:** **Resolved transparently in Phase 3** (`database/repositories/profiles.py`).
- **Refactor Handling:** Removed the non-existent `updated_at` assignment in `database/repositories/profiles.py` (`UPDATE profiles SET script_id = ? WHERE id = ?`) without modifying the `profiles` schema, and verified via `test_profile_script_assignment` in `tests/test_database_baseline.py`.
