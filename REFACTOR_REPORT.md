# NaathFarm — Architecture Refactoring Final Report

- **Branch:** `refactoring` (local commits only; unmerged, unpushed)
- **Baseline Source of Truth (`main`):** `8665e64c55451832dc9c0f63bd091acc713966fd` *(verified untouched)*
- **Technology Stack Preserved:** Python 3.14, FastAPI, Vanilla JS (Native ES Modules), HTML/CSS, SQLite (WAL), Rust workspace (`naath-engine/`). Zero new runtime or test dependencies introduced.

---

## 1. Before & After Directory Structure

### Before (`main` @ `8665e64`)
```text
NaathFarm/
├── app.py                  (2,854 lines — schemas, auth, state composer, 83 routes, WS, startup side effects)
├── db.py                   (1,696 lines — connection, DDL, migrations, seeds, 66 CRUD functions)
├── config.py               (160 lines)
├── vault.py                (73 lines)
├── worker.py               (2,147 lines — includes duplicated guard/backoff/classifier helpers)
├── vps_worker.py           (1,010 lines — duplicated guard/backoff constants + unused imports)
├── trade_hub.py            (1,035 lines)
├── proxy_bridge.py         (471 lines)
├── urnetwork.py            (265 lines)
├── colab_worker.py         (285 lines)
├── static/
│   ├── index.html          (2,094 lines — loaded monolithic /static/app.js)
│   ├── app.js              (8,099 lines — 333 top-level declarations, 59 loose globals)
│   └── styles.css          (4,684 lines — single monolithic stylesheet)
├── naath-engine/           (Rust workspace — untouched)
└── rove-slim/              (Build scripts — untouched)
```

### After (`refactoring`)
```text
NaathFarm/
├── app.py                  (67 lines — lightweight ASGI entrypoint + backward-compatible exports)
├── db.py                   (172 lines — thin backward-compatible façade for all 66 DB functions)
├── runtime_guards.py       (133 lines — shared issue classifier, fatal markers, OOM backoff & RAM/CPU thresholds)
├── config.py, vault.py, worker.py, vps_worker.py, trade_hub.py, proxy_bridge.py, urnetwork.py, colab_worker.py
├── backend/                (39 modules — 3,600 lines total)
│   ├── app_factory.py, runtime.py, dependencies.py, exceptions.py, logging_config.py, websocket.py
│   ├── schemas/            (9 domain schema modules)
│   ├── services/           (8 business-logic service modules)
│   └── routers/            (14 APIRouter modules covering all 82 HTTP routes)
├── database/               (16 modules — 1,914 lines total)
│   ├── connection.py, defaults.py, schema.py, migrations.py, serializers.py
│   └── repositories/       (9 domain repository modules)
├── static/
│   ├── index.html          (2,094 lines — loads <script type="module" src="/static/js/main.js">)
│   ├── styles.css          (11-line cascade-preserving @import manifest)
│   ├── css/                (10 ordered CSS modules — 4,684 lines, 100% content parity)
│   └── js/                 (21 strictly acyclic ES modules — 8,553 lines)
│       ├── state.js, format.js, api.js, components.js, settings_schema.js
│       ├── games/apl.js, games/choptree.js
│       ├── navigation.js, auth.js, dashboard.js, trackstats_modals.js, trackstats.js
│       ├── accounts.js, settings.js, proxies.js, trade.js, owner_tools.js
│       └── websocket.js, events.js, bindings.js, main.js
├── tests/                  (5 isolated regression & integrity test modules — zero extra deps)
│   ├── asgi_client.py
│   ├── test_api_contract_baseline.py
│   ├── test_database_baseline.py
│   ├── test_frontend_parity.py
│   └── test_architecture_integrity.py
├── ARCHITECTURE.md, README.md, REFACTOR_PLAN.md, REFACTOR_PROGRESS.md, KNOWN_ISSUES.md, REFACTOR_REPORT.md
├── naath-engine/           (untouched)
└── rove-slim/              (untouched)
```

---

## 2. Before & After Code Organization

| Area | Before (`main`) | After (`refactoring`) |
|---|---|---|
| **Frontend JS** | 1 file (`static/app.js`, 8,099 lines), 59 loose globals, unguarded listeners, mixed APL + Chop a Tree logic | 21 native ES modules in 7 acyclic layers, centralized `store` + `hooks`, isolated `games/apl.js` & `games/choptree.js`, separated `settings_schema.js` & `trackstats_modals.js`, idempotent `events.js`, explicit 167-handler `bindings.js` |
| **Frontend CSS** | 1 file (`static/styles.css`, 4,684 lines) | 10 ordered domain modules under `static/css/` imported via `static/styles.css` with exact cascade parity |
| **FastAPI Backend** | 1 file (`app.py`, 2,854 lines) with 433-line `build_state_snapshot()`, duplicate hot-reload/gateway handlers, and import-time side effects | 39 modular files under `backend/` (`routers/`, `services/`, `schemas/`, `runtime.py`, `dependencies.py`, `exceptions.py`, `logging_config.py`, `websocket.py`) + 67-line `app.py` |
| **SQLite Layer** | 1 file (`db.py`, 1,696 lines) mixing DDL, migrations, seeds, serializers, and 66 queries | 16 modular files under `database/` (`connection`, `schema`, `migrations`, `serializers`, `defaults`, 9 `repositories/`) + 172-line `db.py` façade |
| **Shared Worker Guards** | Duplicated constants, fatal-error checks, and OOM backoff in `worker.py` and `vps_worker.py`; `app.py` coupled to `worker.py` for issue classification | Extracted into pure zero-dependency `runtime_guards.py` shared by `worker.py`, `vps_worker.py`, and `backend/services/state_service.py` |
| **Automated Tests** | None | 23 isolated tests across 4 test suites (pure-stdlib ASGI HTTP/WS client + temp SQLite + Node v24 ESM checks) |

---

## 3. Files Created, Modified, Moved, and Removed

### Removed (1 file)
- `static/app.js` *(replaced by 21 native ES modules under `static/js/`)*

### Modified (7 files)
- `app.py` *(2,854 → 67 lines; lightweight entrypoint delegating to `backend.app_factory.create_app`)*
- `db.py` *(1,696 → 172 lines; backward-compatible façade delegating to `database/`)*
- `static/index.html` *(switched script tag from `/static/app.js` to `<script type="module" src="/static/js/main.js?v=20261217r1">`)*
- `static/styles.css` *(4,684 → 11-line `@import` manifest loading `static/css/*.css` in exact order)*
- `worker.py` *(imports shared guard/backoff/classifier logic from `runtime_guards.py`)*
- `vps_worker.py` *(imports shared guard/backoff logic from `runtime_guards.py`; removed unused `shutil` and `sys`)*
- `README.md` *(updated repository structure, feature overview, and test instructions)*

### Created (97 files)
- **Backend (`backend/`):** 39 files (`__init__.py`, `app_factory.py`, `dependencies.py`, `exceptions.py`, `logging_config.py`, `runtime.py`, `websocket.py`, 10 `schemas/*.py`, 9 `services/*.py`, 15 `routers/*.py`).
- **Database (`database/`):** 16 files (`__init__.py`, `connection.py`, `defaults.py`, `migrations.py`, `schema.py`, `serializers.py`, 10 `repositories/*.py`).
- **Shared Guards:** `runtime_guards.py`.
- **Frontend CSS (`static/css/`):** 10 files (`base.css`, `gamesettings.css`, `results-apl.css`, `shell.css`, `proxies.css`, `accounts-scripts.css`, `trade.css`, `issues-and-gs-overrides.css`, `results-universal.css`, `modals-and-lanes.css`).
- **Frontend JS (`static/js/`):** 21 files (`state.js`, `format.js`, `api.js`, `components.js`, `settings_schema.js`, `games/apl.js`, `games/choptree.js`, `navigation.js`, `auth.js`, `dashboard.js`, `trackstats_modals.js`, `trackstats.js`, `accounts.js`, `settings.js`, `proxies.js`, `trade.js`, `owner_tools.js`, `websocket.js`, `events.js`, `bindings.js`, `main.js`).
- **Tests (`tests/`):** 6 files (`__init__.py`, `asgi_client.py`, `test_api_contract_baseline.py`, `test_database_baseline.py`, `test_frontend_parity.py`, `test_architecture_integrity.py`).
- **Documentation:** 5 files (`ARCHITECTURE.md`, `REFACTOR_PLAN.md`, `REFACTOR_PROGRESS.md`, `KNOWN_ISSUES.md`, `REFACTOR_REPORT.md`).

---

## 4. Major Architectural Improvements

1. **Zero Circular Dependencies Enforced by Tests:** Both the Python module graph (70+ production modules) and the JavaScript ES module graph (21 modules) are strictly acyclic DAGs, continuously enforced by `test_zero_circular_python_imports` and `test_es_module_graph_acyclic_and_complete`.
2. **Elimination of Duplicated Backend & Worker Logic:**
   - Local (`/api/internal/hot/*`) and remote (`/api/remote/hot/*`) live hot-reload logic consolidated into `backend/services/hot_reload_service.py`.
   - SmartProxy & Premium Gateway validation/testing consolidated into `backend/services/proxy_service.py`.
   - Worker backoff, OOM exit codes, fatal markers, and issue classification consolidated into `runtime_guards.py`.
3. **Clean Separation of Game-Specific Logic:** Anime Pixel Legends (`static/js/games/apl.js`) and Chop a Tree / Universal multi-game aggregation (`static/js/games/choptree.js`) are cleanly isolated and directly unit-testable in Node ESM without a browser.
4. **Safe Transaction & Path Handling:** `database/connection.py` guarantees rollback on exceptions and deterministic connection closing (preventing SQLite handle leaks on Windows) while preserving full compatibility with `db.DB_PATH` and `config.DB_PATH`.
5. **Transparent Resolution of Baseline Bugs (Documented in `KNOWN_ISSUES.md`):**
   - **KI-01:** Single `init_db()` now cleanly initializes `vaults.user_id` and `vaults.script_id` on fresh DBs, and legacy DB upgrades preserve `script_id` non-destructively.
   - **KI-02:** Restored `proxy_mode`, `proxy_countries`, and `notes` onto `VaultPayload`, restoring `POST /api/vaults` and `PUT /api/vaults/{vault_id}`.
   - **KI-04:** Eliminated import-time filesystem side effects in backend submodules via `backend/runtime.py`.
   - **KI-06:** Fixed `set_profile_script()` referencing non-existent `profiles.updated_at`.

---

## 5. Remaining Technical Debt

- **Large Worker Orchestrators (`worker.py` 2,077 lines, `trade_hub.py` 1,035 lines, `vps_worker.py` 972 lines):** Left structurally intact beyond extracting `runtime_guards.py` to avoid high-risk behavioral drift in process lifecycle, Roblox API interactions, and multi-banker trade state machines without live test harnesses.
- **Large Frontend Feature Views (`static/js/trackstats.js` 1,226 lines, `static/js/accounts.js` 951 lines, `static/js/settings.js` 868 lines):** Primarily HTML template builders; further micro-splitting was intentionally avoided per KISS/no-arbitrary-line-counts guidance.
- **Inline HTML `on*=` Handlers (`static/index.html` & JS templates):** 167 inline handlers are explicitly bound on `window` via `static/js/bindings.js` to preserve 100% HTML compatibility; migrating to delegated `data-action` attributes can be done safely in a future dedicated UI pass.
- **WebSocket Disconnect Detection (`KI-03`):** `backend/websocket.py` preserves the baseline `await asyncio.sleep(1.0)` send loop without concurrent `receive()` polling.
- **Synchronous `sqlite3` Calls Inside Async FastAPI Handlers:** Matches baseline behavior; SQLite WAL is fast for single-node scale, though high concurrent write bursts could later wrap heavy queries with `asyncio.to_thread`.

---

## 6. Test Results & Actual Evidence

All tests ran in isolated temporary directories using synthetic data (production `data/panel.db`, keys, and live Roblox/VPS processes were never accessed):

### Commands Executed
1. **Python bytecode compilation check:**
   `python -m compileall -q app.py db.py runtime_guards.py config.py vault.py proxy_bridge.py urnetwork.py worker.py trade_hub.py vps_worker.py colab_worker.py backend database tests` → **Exit code 0**
2. **Full automated regression & architecture integrity suite:**
   `python -m unittest discover -s tests -v` → **Ran 23 tests in 3.532s — OK**

### Summary of Verified Test Coverage (23 / 23 Passing)
- `tests/test_api_contract_baseline.py` (4 tests):
  - Exact 83-route registration parity (82 HTTP + `/ws`) against `main` baseline `8665e64`.
  - Unauthenticated `/` (200), `/api/auth/me` (`needs_setup=True`), `/api/state` (401), `/ws` (close `4401`).
  - Owner setup, `/api/state` 16-key snapshot schema, Game CRUD, `POST/PUT /api/vaults` (KI-02 verified), Scripts CRUD, Folder script override, `/api/internal/hot/check` & `/pull` (including `noscript_0`), authenticated `/ws` snapshot streaming.
  - Member Gmail-only registration, Gmail login, RBAC privacy stripping (`host=None`, `scripts=[]`, no `vault.script_id`, no `ram_mb`/`cpu_pct`), member 403 guards on owner routes, account bulk import & `export-cookies` round-trip, per-folder Game Settings isolation.
- `tests/test_database_baseline.py` (9 tests):
  - All 13 tables created & idempotent on single `init_db()` (KI-01 verified).
  - Non-destructive migration of a synthetic legacy pre-`user_id`/pre-`script_id` SQLite database retaining existing rows.
  - All 66 `db.*` public functions exported & callable.
  - Multi-user CRUD, Gmail lookup, license key creation/redemption, games/vaults/scripts override resolution, `set_profile_script` (KI-06 verified), AES-256-GCM `CookieVault` encrypt/decrypt parity, per-folder Game Settings & No-Script detection, proxies & provider configs.
- `tests/test_frontend_parity.py` (5 tests):
  - `node --check` V8 syntax check across all 21 ES modules under `static/js/`.
  - 100% of inline HTML and JS template `on*=` handlers defined AND bound in `static/js/bindings.js`.
  - Strictly acyclic ES module dependency graph with 0 missing exports and 100% registered `hooks.*`.
  - Real Node v24.18.0 ESM runtime loading of all 21 modules + unit tests for `format.js`, `games/choptree.js`, `settings.js`, and `bindings.js`.
  - CSS `@import` resolution and brace balance across `static/styles.css` and all 10 `static/css/*.css` modules.
- `tests/test_architecture_integrity.py` (5 tests):
  - Zero circular imports across all production Python modules (`backend/`, `database/`, root).
  - Zero unused top-level imports across all production Python modules.
  - Lightweight `app.py` (< 120 lines), concise `db.py` façade (< 220 lines), legacy `static/app.js` removed.
  - Unit tests for `runtime_guards.py` (issue classifier, fatal-error guard, OOM exponential backoff) and pure backend services (`auth_service`, `account_service`, `proxy_service`, `trackstats_service`).

---

## 7. Unverified Functionality (Explicit Disclosure)

Per strict verification rules, the following external/live runtime capabilities were **NOT executed** during testing and therefore remain runtime-unverified in this automated pass:
- Live Roblox authentication (`users.roblox.com`), cookie checking against Roblox APIs, or spawning live `rove` / `naath-engine` sessions.
- Live external proxy network probes (URnetwork `ur.io` API calls, FlameProxies / SmartProxy / Premium Gateway upstream connections, `SmartProxyBridge` live socket relaying).
- Live Auto-Trade Hub multi-banker sweeps against live Roblox servers (`games.roblox.com` quiet server lookup + in-game trade execution).
- Live remote VPS/Colab node execution (`vps_worker.py` / `colab_worker.py` running on remote Linux/Windows hosts).
- Live browser visual rendering / interactive click-through in a real desktop browser (verified statically and via Node v24 ESM + handler binding parity, not via headless Chromium).
- Rust workspace build (`cargo test --workspace` / `cargo build --release` in `naath-engine/`) — untouched during this refactoring.

---

## 8. Known Regressions & Compatibility Risks

- **Confirmed Regressions:** **None** detected across all 23 automated regression and parity tests.
- **Low Compatibility Risks to Note:**
  1. **Browser ES Module Support & Cache Busting:** `static/index.html` now uses `<script type="module" src="/static/js/main.js?v=20261217r1">`. All modern browsers support native ES modules; browsers with cached older `index.html` will refresh cleanly because the server sets `Cache-Control: no-store` on `/` and `/static/*`.
  2. **CSS `@import` Requests:** `static/styles.css` loads 10 modular files under `/static/css/` over HTTP; on localhost/LAN/HTTP2 latency is negligible, and cascade order is preserved 100% identically to baseline.
  3. **Direct Monkey-Patching of Internal `app.py` Globals:** Existing public symbols (`app`, `vault`, `fleet`, `trade_hub`, `INGEST_TOKEN`, `OWNER_KEY`, `SESSION_SECRET`, `build_state_snapshot`, `parse_account_line`, `normalize_proxy_line`) remain re-exported at top level of `app.py`; however, runtime mutations (like rotating `INGEST_TOKEN`) now update `backend.runtime.get_runtime().ingest_token` and `fleet.ingest_token` rather than an `app.INGEST_TOKEN` module global.
  4. **Standalone `vps_worker.py` Deployment:** `vps_worker.py` now imports `runtime_guards.py` alongside its existing imports of `config.py` and `proxy_bridge.py`. Remote VPS deployments pulling the repository work seamlessly; anyone copying individual files manually must include `runtime_guards.py` alongside `config.py` and `proxy_bridge.py`.
