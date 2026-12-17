# NaathFarm — Refactoring Progress Tracker

- **Active Branch:** `refactoring`
- **Baseline (`main`) Commit:** `8665e64c55451832dc9c0f63bd091acc713966fd`

| Phase | Scope | Status | Test Evidence |
|---|---|---|---|
| **Phase 0** | Baseline audit, dependency map, `REFACTOR_PLAN.md`, `KNOWN_ISSUES.md`, isolated baseline regression tests (`tests/`) | **DONE** | `14/14` unittest passing in `1.37s` (isolated temp DB + ASGI HTTP/WS + JS/CSS parity) |
| **Phase 1** | Frontend ES Modules (`static/js/`) & modular CSS (`static/css/`) | **DONE** | `16/16` unittest passing in `2.40s` (`node --check`, zero circular imports, 167 inline handlers bound, Node ESM runtime + unit checks, CSS brace & import parity) |
| **Phase 2** | Backend FastAPI modular architecture (`backend/` routers, services, schemas, deps) | **DONE** | `16/16` unittest passing in `2.51s` (all 83 routes verified, `POST/PUT /api/vaults` restored, RBAC/WS/Hot-Reload verified, `0` circular imports across 61 Python modules) |
| **Phase 3** | Database modularization (`database/` connection, schema, migrations, repositories) | **DONE** | `18/18` unittest passing in `2.51s` (all 66 `db` functions preserved, single `init_db()` verified, non-destructive legacy DB migration verified, AES-256-GCM compatibility verified) |
| **Phase 4** | Cross-cutting modularity & separation of concerns | **DONE** | `18/18` unittest passing in `2.63s` (`runtime_guards.py` extracted, `settings_schema.js` & `trackstats_modals.js` isolated, `state_service.py` decoupled from `worker.py`) |
| **Phase 5** | Code quality, dead-code/unused-import cleanup, typing & logging | **DONE** | `0` unused top-level imports across 85 Python files, standardized `backend/logging_config.py`, typed backend/database/guard modules |
| **Phase 6** | Full parity audit, circular-dependency check, final documentation (`ARCHITECTURE.md`, `README.md`, `REFACTOR_REPORT.md`) | **DONE** | `23/23` unittest passing in `3.53s` (all 83 routes, 66 `db` APIs, 21 ES modules, 10 CSS modules, 0 circular imports in Python & JS, 0 unused imports, non-destructive legacy DB migration) |

## Phase Log
### Phase 0 — Completed
- Verified clean working tree on non-`main` branch `refactoring` at `8665e64`.
- Mapped all 83 FastAPI routes, 13 SQLite tables, 66 `db.py` public functions, 260 JS functions, 162 inline HTML/template handlers, and 38 CSS sections.
- Built zero-dependency isolated test suite (`tests/asgi_client.py`, `tests/test_database_baseline.py`, `tests/test_api_contract_baseline.py`, `tests/test_frontend_parity.py`).
- Discovered and documented 2 pre-existing baseline bugs in `KNOWN_ISSUES.md` without modifying `main` or silently altering business logic.

### Phase 1 — Completed
- Split `static/styles.css` (4,684 lines) into 10 strictly cascade-ordered modules under `static/css/` (`base.css`, `gamesettings.css`, `results-apl.css`, `shell.css`, `proxies.css`, `accounts-scripts.css`, `trade.css`, `issues-and-gs-overrides.css`, `results-universal.css`, `modals-and-lanes.css`) imported via `static/styles.css` manifest with 100% content parity.
- Decomposed `static/app.js` (8,099 lines, 333 declarations) into 19 strictly acyclic native ES modules under `static/js/`:
  - Foundation: `state.js` (centralized `store` + acyclic `hooks` registry), `format.js`, `api.js`
  - Shared UI: `components.js`
  - Game-specific presentation: `games/apl.js`, `games/choptree.js`
  - Feature modules: `navigation.js`, `auth.js`, `dashboard.js`, `trackstats.js`, `accounts.js`, `settings.js`, `proxies.js`, `trade.js`, `owner_tools.js`
  - Runtime orchestration: `websocket.js`, `events.js` (idempotent listener guard), `bindings.js` (explicit `window` bindings for all 167 inline HTML/template handlers), `main.js`
- Replaced inline `gsScriptEditorState` global mutations in Game Settings Studio markup with clean `updateGsScriptEditorField(...)` handler.
- Updated `static/index.html` to `<script type="module" src="/static/js/main.js?v=20261217r1"></script>` and removed monolithic `static/app.js`.
- Verified with `node --check`, static acyclic ES import verifier, real Node v24 ESM runtime & unit tests, and full `unittest` suite (`16/16` OK).

### Phase 2 — Completed
- Refactored monolithic `app.py` (2,854 lines) into a modular `backend/` FastAPI package + lightweight 65-line `app.py` entrypoint:
  - Core: `backend/logging_config.py`, `backend/runtime.py` (`AppRuntime` singleton resolving KI-04), `backend/exceptions.py`, `backend/dependencies.py`, `backend/app_factory.py`, `backend/websocket.py`.
  - Schemas (`backend/schemas/`): `auth.py`, `accounts.py`, `games.py`, `vaults.py` (transparently restoring `VaultPayload` fields for KI-02), `scripts.py`, `proxies.py`, `fleet.py`, `trade.py`, `remote.py`.
  - Services (`backend/services/`): `auth_service.py`, `account_service.py`, `trackstats_service.py`, `state_service.py` (decomposed `build_state_snapshot`), `proxy_service.py`, `hot_reload_service.py` (unified local/remote hot-reload), `remote_service.py`, `binary_service.py`.
  - Routers (`backend/routers/`): 14 `APIRouter` modules (`pages`, `auth`, `admin`, `games`, `vaults`, `accounts`, `scripts`, `profiles`, `proxies`, `game_settings`, `fleet`, `trade`, `remote`, `system`) preserving all 82 HTTP routes + `/ws`.
- Verified with `compileall`, AST circular-dependency check (61 modules, 0 cycles), and full `unittest` suite (`16/16` OK).

### Phase 3 — Completed
- Refactored monolithic `db.py` (1,696 lines) into a modular `database/` package + thin backward-compatible `db.py` façade (177 lines exporting all 66 functions and constants):
  - Core: `database/connection.py` (WAL + foreign keys + auto-rollback/close + dynamic path binding), `database/defaults.py`, `database/schema.py` (canonical 13-table DDL resolving KI-01), `database/migrations.py` (non-destructive legacy migrations + idempotent seeding), `database/serializers.py`.
  - Repositories (`database/repositories/`): `accounts.py`, `games.py`, `vaults.py`, `scripts.py`, `profiles.py` (resolving KI-06 transparently), `settings.py`, `proxies.py`, `providers.py`, `users.py`.
- Verified single-call `init_db()` idempotency, non-destructive upgrade of a synthetic legacy pre-`user_id` SQLite database, AES-256-GCM encryption compatibility, and full `unittest` suite (`18/18` OK).

### Phase 4 & Phase 5 — Completed
- Extracted duplicated worker watchdog thresholds, fatal-auth markers, issue classification (`classify_issue_reason`), and OOM exponential reconnect backoff (`compute_reconnect_backoff`) shared by `worker.py` and `vps_worker.py` into a pure, zero-dependency module `runtime_guards.py`.
- Decoupled `backend/services/state_service.py` from `worker.py` by importing `classify_issue_reason` directly from `runtime_guards.py`.
- Separated declarative Game Settings presets/schema (`static/js/settings_schema.js`) from UI logic (`static/js/settings.js`), and isolated TrackStats breakdown/inventory modals (`static/js/trackstats_modals.js`) from main TrackStats rendering (`static/js/trackstats.js`).
- Removed verified unused imports (`shutil`, `sys` in `vps_worker.py`), verified `0` remaining unused top-level imports across all Python modules, and verified `18/18` tests passing.

### Phase 6 — Completed
- Added `tests/test_architecture_integrity.py` enforcing zero circular Python imports, zero unused top-level imports, lightweight `app.py`/`db.py` constraints, and pure unit tests for `runtime_guards`, `account_service`, `auth_service`, `proxy_service`, and `trackstats_service`.
- Verified `compileall` across all Python packages, `node --check` across all 21 ES modules, real Node v24 ESM runtime & unit assertions, CSS import/brace balance, and full `unittest` suite (`23/23` OK in `3.53s`).
- Produced final deliverables: `ARCHITECTURE.md`, updated `README.md`, finalized `KNOWN_ISSUES.md`, `REFACTOR_PROGRESS.md`, and comprehensive `REFACTOR_REPORT.md`.
- Confirmed `main` branch remains untouched at baseline commit `8665e64c55451832dc9c0f63bd091acc713966fd`.
