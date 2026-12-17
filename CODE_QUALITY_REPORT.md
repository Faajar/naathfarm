# NaathFarm — Independent Architecture & Code Quality Review

- **Reviewer Role:** Principal Software Engineer (Independent Review)
- **Baseline (`main`):** `8665e64c55451832dc9c0f63bd091acc713966fd` *(verified untouched)*
- **Reviewed Branch (`refactoring`):** Audited at `33b86f3`, updated with low-risk behavior-preserving cleanups and regression guards
- **Methodology:** Static Python AST & JS module graph analysis, cyclomatic complexity (McCabe approximation), multi-line duplication hashing, layer-boundary import checks, stdlib `trace` statement coverage, OpenAPI + live ASGI behavioral diff (`main` vs `refactoring`), Node v24 ESM runtime smoke, and offline Rust workspace tests.

---

## 1. Architecture Assessment

### Executive Verdict

**Verdict: Net Positive Architectural Improvement — Sound Modular Foundation with Uneven Execution Depth.**

Compared to the `main` baseline (`app.py` 2,854 LOC, `db.py` 1,696 LOC, `static/app.js` 8,099 LOC, `static/styles.css` 4,684 LOC, zero automated tests), the refactoring delivers a **substantial, real maintainability improvement** without violating the zero-build technology stack or introducing framework bloat:

- **Genuine wins:**
  - `database/` is the cleanest subsystem in the repository: **zero upper-layer leaks**, strictly unidirectional dependencies (`db.py` → `database/repositories/*` → `database/{connection,serializers,defaults}`), deterministic SQLite rollback/close, and **75.4%** automated statement coverage.
  - Both Python (70+ production modules) and JavaScript (21 ES modules) import graphs are **strictly acyclic** (0 circular dependencies), automatically enforced by tests.
  - `build_state_snapshot()` dropped from a single **433 LOC / CC=204** function in `main` to a **76 LOC / CC=35** composer delegating to focused helpers (`aggregate_trackstats`, `build_smartproxy_summary`, `_build_countries_summary`, `build_visible_accounts`).
  - `runtime_guards.py` cleanly eliminated duplicated watchdog, backoff, and failure-classification logic between `worker.py` and `vps_worker.py` and decoupled `state_service.py` from `worker.py`.
  - Automated verification went from **0 tests on `main`** to **36 isolated Python/Node tests + 6 Rust unit tests** with **100% OpenAPI path/method/schema parity** and **0 static JS scope leaks**.

- **Where execution fell short of claims:**
  - **File-level splitting outpaced function-level decomposition on the frontend:** `static/app.js` was split into 21 ES modules, yet the 5 largest mega-functions (`renderTrackStatsView` at **1,057 LOC / CC=387**, `renderVault` 263 LOC / CC=98, `renderProxies` 262 LOC / CC=131, `renderTradeView` 260 LOC / CC=85, `buildScopedTrackStats` 255 LOC / CC=135) survived nearly untouched.
  - **Backend router/service boundary is uneven:** 8 of 14 routers import zero services and execute orchestration directly; several routers and services read private `rt.fleet._*` internals; and `backend/routers/proxies.py` bypassed the repository layer with raw SQL *(fixed in this review)*.
  - **Logging & import-time isolation were only partially completed:** `backend/logging_config.py` was only adopted in 1 file before this review (now 2), and `import app` still eagerly calls `create_app()` → `init_runtime()` at module scope.
  - **Documentation drifted after the QA remediation commit (`33b86f3`)**, leaving stale module counts, test counts, and regression claims in `REFACTOR_REPORT.md`.

### Evaluation Against Core Engineering Dimensions

| Dimension | Rating | Measurable Evidence & Assessment |
|---|---|---|
| **Separation of Concerns** | **Good (DB/CSS) / Mixed (Routers/JS)** | `database/` cleanly separates connection, DDL, migrations, serialization, and 9 domain repositories. In `backend/`, `remote.py`, `pages.py`, `system.py` are thin, while `proxies.py` (417 LOC), `accounts.py` (262 LOC), `fleet.py` (145 LOC), and `trade.py` (157 LOC) retain substantial orchestration. |
| **Module Boundaries** | **Good (1 violation fixed)** | `database/` has 0 leaks to `backend/`/`worker`. 1 confirmed router→SQLite bypass (`proxies.py:417`) was fixed and locked down with an AST test. 5 backend files still reach into private `rt.fleet._*` fields (`accounts.py`, `fleet.py`, `remote.py`, `hot_reload_service.py`, `remote_service.py`). |
| **Dependency Direction** | **Strong** | Unidirectional DAG across both languages: `app.py` → `backend/app_factory` → `routers` → `dependencies`/`services` → `runtime`/`db` → `database/*`; JS layers L6 (`main.js`) → L0 (`state.js`, `format.js`, `api.js`, `settings_schema.js`). |
| **Circular Dependencies** | **Excellent (0 cycles)** | Verified 0 true cycles in Python (`test_zero_circular_python_imports`) and 0 cycles in JS (`test_es_module_graph_acyclic_and_complete`). *(Note: `backend/routers/__init__.py` merely aggregates its child modules.)* |
| **Code Duplication** | **Improved (6 blocks eliminated)** | Phase 2–4 deduplicated hot-reload, gateway config, and worker guards. This review eliminated 6 additional confirmed duplicates (member quota guard, proxy access guard, `profiles.py` SQL tuple, gateway quota math, `loadVisibleTiers`, `apl.js` usage recorder). Remaining duplication sits in `worker.py` vs `vps_worker.py` embedded Luau hot-reload template and `trackstats.js` table templates. |
| **Function Complexity** | **Improved (Py) / Unchanged (JS)** | Python average CC improved **8.07 → 7.26** (peak `build_state_snapshot` CC **204 → 35**). JS peak complexity remains extreme (`renderTrackStatsView` **CC=387, 1,057 LOC**). Core worker orchestrators remain complex (`_inspect_rove_json_summary` CC=83, `_run_real_worker` CC=78, `_run_tab_loop` CC=74). |
| **Naming Consistency** | **Fair** | Domain mixes `vault` (DB/routes) with `folder` (UI/error strings/`FolderScriptPayload`); env vars mix `ROVE_*`, `NAATH_*`, and unprefixed `PANEL_URL`/`NODE_TOKEN`; API error strings mix Indonesian and English (inherited from `main`, preserved for backward compatibility). |
| **Global Mutable State** | **Fair** | Improved from 59 loose JS globals to 1 centralized `store` + `hooks` registry. Backend retains 3 module-level mutable holders: `backend/runtime.py:_runtime`, `backend/services/trackstats_service.py:_TRACK_HISTORY`, and `database/connection.py:_custom_db_path`. |
| **Error Handling** | **Fair** | `backend/exceptions.py` catches unhandled 500s (but echoes raw `str(exc)`). Several CRUD routes wrap full DB writes in broad `except Exception` → HTTP 400. Silent WebSocket swallow in `backend/websocket.py` was fixed in this review; only 1 silent `except Exception: pass` remains in `backend/` (`remote_service.py:70` best-effort `[TRACKSTATS]` JSON log parse). |
| **Configuration Management** | **Fair** | `os.getenv`/`os.environ` lookups are scattered across **7 files** (`config.py`, `app.py`, `backend/runtime.py`, `backend/logging_config.py`, `vault.py`, `runtime_guards.py`, `vps_worker.py`). `ROVE_PANEL_PORT` is read independently in both `app.py:66` and `backend/runtime.py:81`. |
| **Testability** | **Strong leap vs `main`** | Grew from **0 → 36 Python/Node tests + 6 Rust tests** with isolated temp SQLite and zero external dependencies. However, statement coverage is uneven across backend routers (`proxies.py` 13.6%, `fleet.py` 15.6%, `trade.py` 16.3%, `accounts.py` 24.4%). |
| **Maintainability** | **Significantly Improved** | Finding and modifying a route, query, CSS section, or game parser takes seconds instead of searching 8,099-line/2,854-line monoliths, with regression tests catching breakage immediately. |
| **Unnecessary Abstractions** | **Low (Acceptable)** | No overengineered DI container, ORM, or event bus was introduced. `db.py` façade and `hooks` registry are pragmatic compatibility bridges rather than speculative abstractions. |
| **Dead Code** | **Fair** | 1 newly introduced dead duplicate (`components.js:loadVisibleTiers`) was eliminated in this review. 10 pre-existing dead JS functions from `main` (whose HTML controls were removed prior to refactoring) and 1 unused helper (`backend/runtime.py:reset_runtime`) remain documented below. |
| **Documentation Accuracy** | **Needs Sync** | `ARCHITECTURE.md` and `README.md` are broadly helpful, but `REFACTOR_REPORT.md` has stale counts (39 vs 41 backend files, 23 vs 36 tests, "None" regressions pre-QA) and `KNOWN_ISSUES.md` overstates KI-04 completion. |

### Specific Refactoring Anti-Pattern Audit

| Anti-Pattern Investigated | Verdict | Concrete Evidence |
|---|---|---|
| **Excessive file fragmentation** | **Mild (Schemas only)** | `refactoring` has 23 files `<50` LOC (vs 0 in `main`): 5 one-line `__init__.py` markers, `static/styles.css` (11-line manifest), 8 of 9 `backend/schemas/*.py` files (20–39 LOC each; all 9 total 288 LOC), `exceptions.py` (22 LOC), `pages.py` (23 LOC), `logging_config.py` (33 LOC), `binary_service.py` (36 LOC). Domain routing/repository splits are healthy; `backend/schemas/` is mildly over-split, though low-harm and readable. |
| **Unnecessary wrapper functions** | **No** | AST scan found only **1** thin single-call wrapper in `backend/`/`database/` (`backend/routers/pages.py:index`). `db.py` re-exports symbols directly via imports rather than wrapping 66 functions in forwarding `def`s. |
| **Excessive abstraction layers** | **No** | Layer depth is pragmatic: Router → (Service) → `db` façade → Repository → SQLite. No generic `BaseRepository`, `AbstractService`, or redundant DTO mapping layer was added. |
| **Complicated dependency chains** | **Mild (JS fan-in/depth)** | Python import graph is shallow (max depth ~4). JS ES module DAG has **max depth 7** (`main.js` → `events.js` → `websocket.js` → `trackstats.js` → `trackstats_modals.js` → `components.js` → `state.js`) and high hub fan-in on `state.js` (14), `format.js` (12), `api.js` (10), `components.js` (9). Understandable for a vanilla SPA, though `main.js`/`bindings.js`/`websocket.js` touch almost every feature module. |
| **Duplicate utility modules** | **Fixed (was 1)** | No parallel `utils.py`/`helpers.py` proliferation. The one confirmed utility duplication introduced by refactoring (`_loadInitialVisibleTiers` in `state.js` vs `loadVisibleTiers` in `components.js`, with divergent tier validation) was consolidated in this review. |
| **Hidden side effects** | **Confirmed (2)** | (1) `import app` still executes `create_app()` → `init_runtime()` (`app.py:26`), mutating `data/` and DB if imported before overriding `config.DB_PATH`. (2) `import "./trade.js"` mutates `store.tradeFiltersByMode` at module evaluation time (`static/js/trade.js:40-46`). |
| **Tight coupling between unrelated modules** | **Mild** | 5 backend modules access private `rt.fleet._*` fields (`_remote_account_ids`, `_naath_account_ids`, `_settings_luau_header`, `_inspect_rove_json_summary`, `_remote_failover_*`); `backend/routers/accounts.py` imports `worker.resolve_roblox_username_from_cookie`; `backend/services/state_service.py` imports `urnetwork.POPULAR_COUNTRIES`. |
| **New framework-like structures without clear benefits** | **No (1 pragmatic pattern to watch)** | No custom router/DI/ORM micro-framework was invented. The `hooks` runtime callback registry (`state.js:103`, called 45× for `hooks.refreshOnce`) is the closest pattern: it solved circular imports cleanly without bundlers, but sacrifices static call-site verification (mitigated by `test_es_module_graph_acyclic_and_complete`). |

---

## 2. Before and After Comparison (`main` vs `refactoring`)

### Codebase Footprint & Complexity Metrics

| Metric | Baseline `main` (`8665e64`) | Refactored Pre-Cleanup (`33b86f3`) | Refactored Post-Cleanup (Current) |
|---|---:|---:|---:|
| **Core panel Python (`app.py`, `db.py`, `runtime_guards.py`)** | 2 files / 4,550 LOC | 3 files / 379 LOC | 3 files / 381 LOC |
| **`backend/` package** | 0 files / 0 LOC | 41 files (37 modules) / 3,600 LOC | 41 files (37 modules) / 3,613 LOC |
| **`database/` package** | 0 files / 0 LOC | 16 files (14 modules) / 1,914 LOC | 16 files (14 modules) / 1,912 LOC |
| **Workers & standalone tools (`*.py`, `rove-slim/`)** | 9 files / 5,681 LOC | 9 files / 5,571 LOC | 9 files / 5,571 LOC |
| **Frontend JS (`static/app.js` → `static/js/*.js`)** | 1 file / 8,099 LOC | 21 files / 8,519 LOC | 21 files / 8,484 LOC |
| **Frontend CSS (`static/styles.css` + `static/css/*.css`)** | 1 file / 4,684 LOC | 11 files / 4,695 LOC | 11 files / 4,695 LOC |
| **HTML (`static/index.html`)** | 1 file / 2,094 LOC | 1 file / 2,094 LOC | 1 file / 2,094 LOC |
| **Rust (`naath-engine/**/*.rs`)** | 10 files / 2,194 LOC | 10 files / 2,194 LOC | 10 files / 2,194 LOC |
| **Automated tests (`tests/`)** | 0 files / 0 LOC | 8 files / 1,744 LOC | 8 files / 1,834 LOC |
| **File size distribution (`py/js/css` excl. tests)** | `<50`: 0 · `50-149`: 1 · `150-499`: 5 · `500-999`: 0 · `1000+`: 7 | `<50`: 23 · `50-149`: 33 · `150-499`: 32 · `500-999`: 9 · `1000+`: 4 | `<50`: 23 · `50-149`: 33 · `150-499`: 32 · `500-999`: 9 · `1000+`: 4 |
| **Python functions / avg Cyclomatic Complexity** | 329 fns / **8.07** (35 with CC > 15) | 357 fns / **7.39** (37 with CC > 15) | 362 fns / **7.26** (36 with CC > 15) |
| **Peak Python function LOC / CC (panel code)** | `build_state_snapshot`: **433 LOC / CC=204** | `aggregate_trackstats`: **166 LOC / CC=64** | `aggregate_trackstats`: **166 LOC / CC=64** |
| **Peak JS function LOC / CC** | `renderTrackStatsView`: **1,057 LOC / CC=387** | `renderTrackStatsView`: **1,057 LOC / CC=387** | `renderTrackStatsView`: **1,057 LOC / CC=387** |
| **Circular imports (Python / JS)** | 0 / 0 *(monolithic)* | **0 / 0** | **0 / 0** |
| **Raw SQL / `get_conn()` in HTTP routers** | N/A *(monolithic `app.py`)* | 1 (`proxies.py:417`) | **0** *(enforced by test)* |
| **Silent `except Exception: pass` in panel/DB** | 2 | 2 | **1** (`remote_service.py:70` JSON parse) |
| **Automated Tests (Python+Node / Rust)** | 0 / 6 | 33 / 6 | **36 / 6** |
| **Measured Statement Line Coverage (`trace`)** | **0.0%** | Core 88.9% · DB 75.2% · Backend 53.1% · Workers 14.5% | **Core 88.9% · DB 75.4% · Backend 54.2% · Workers 14.5%** |

### Largest Modules Comparison

| Rank | Baseline `main` (Python + JS) | Current `refactoring` (Python) | Current `refactoring` (JS) |
|---:|---|---|---|
| 1 | `static/app.js` — **8,099 LOC** | `worker.py` — **2,076 LOC** *(untouched orchestrator)* | `static/js/trackstats.js` — **1,226 LOC** |
| 2 | `static/styles.css` — **4,684 LOC** | `trade_hub.py` — **1,035 LOC** *(untouched orchestrator)* | `static/js/accounts.js` — **951 LOC** |
| 3 | `app.py` — **2,854 LOC** | `vps_worker.py` — **971 LOC** *(untouched orchestrator)* | `static/js/settings.js` — **869 LOC** |
| 4 | `worker.py` — **2,147 LOC** | `proxy_bridge.py` — **471 LOC** | `static/js/proxies.js` — **704 LOC** |
| 5 | `db.py` — **1,696 LOC** | `backend/routers/proxies.py` — **417 LOC** | `static/js/trade.js` — **673 LOC** |
| 6 | `trade_hub.py` — **1,035 LOC** | `database/repositories/accounts.py` — **293 LOC** | `static/js/settings_schema.js` — **576 LOC** |
| 7 | `vps_worker.py` — **1,010 LOC** | `colab_worker.py` — **285 LOC** | `static/js/auth.js` — **542 LOC** |
| 8 | `proxy_bridge.py` — **471 LOC** | `backend/services/state_service.py` — **284 LOC** | `static/js/owner_tools.js` — **446 LOC** |
| 9 | `colab_worker.py` — **285 LOC** | `urnetwork.py` — **265 LOC** | `static/js/dashboard.js` — **425 LOC** |
| 10 | `urnetwork.py` — **265 LOC** | `backend/services/trackstats_service.py` — **272 LOC** | `static/js/games/apl.js` — **369 LOC** |

### Largest & Most Complex Functions (Current `refactoring`)

| Scope | Function | Location | Lines | Est. CC | Notes |
|---|---|---|---:|---:|---|
| **JS** | `renderTrackStatsView()` | `static/js/trackstats.js:170` | **1,057** | **387** | 86% of file; mixes APL, Chop a Tree, Universal tabs & tables |
| **JS** | `buildScopedTrackStats()` | `static/js/games/apl.js:141` | 229 | 129 | Reduced by 26 LOC via `recordUsage` helper in this review |
| **JS** | `renderProxies()` | `static/js/proxies.js:249` | 262 | 131 | SmartProxy + Premium + Custom pool HTML builder |
| **JS** | `renderVault()` | `static/js/accounts.js:594` | 263 | 98 | Vault folder cards, filter chips, account table rows |
| **JS** | `renderTradeView()` | `static/js/trade.js:325` | 260 | 85 | Multi-game Auto-Trade controls & live lane status |
| **Python** | `_run_real_worker()` | `worker.py:1188` | 291 | 78 | Local Rove process lifecycle + auto-reconnect loop |
| **Python** | `_run_tab_loop()` | `vps_worker.py:504` | 279 | 74 | Remote VPS worker process loop |
| **Python** | `_run_job()` | `trade_hub.py:852` | 184 | 66 | Multi-banker Auto-Trade job state machine |
| **Python** | `aggregate_trackstats()` | `backend/services/trackstats_service.py:99` | 166 | 64 | Largest refactored panel function (extracted from 433-LOC snapshot) |
| **Python** | `_inspect_rove_json_summary()` | `worker.py:1769` | 155 | **83** | Highest Python cyclomatic complexity |
| **Python** | `build_smartproxy_summary()` | `backend/services/state_service.py:93` | 102 | 64 | Proxy/gateway role-filtered summary builder |
| **Python** | `start_trade_sweep()` | `backend/routers/trade.py:58` | 93 | 46 | Thick router handler doing receiver/sender/vault resolution |

### Dependency Hub Relationships

- **Highest Python Fan-In (depended on by most modules):** `backend.runtime` (23), `db` (22), `backend.dependencies` (15), `config` (13), `database.connection` (11), `database.serializers` (8).
- **Highest Python Fan-Out (depends on most internal modules):** `backend.routers` registry (17), `db` façade (13), `backend.routers.accounts` (7), `backend.routers.proxies` (7), `app` (6), `backend.routers.remote` (6), `backend.services.state_service` (6).
- **Highest JS Fan-In:** `state.js` (14), `format.js` (12), `api.js` (10), `components.js` (9).
- **Highest JS Fan-Out:** `bindings.js` (13), `main.js` (12), `websocket.js` (10), `trackstats.js` (6).

---

## 3. Confirmed Maintainability Problems

| ID | Severity | Origin | Location | Confirmed Problem | Status |
|---|---|---|---|---|---|
| **CQ-01** | **High** | Refactored | `backend/routers/proxies.py:417-422` | **Layer boundary violation:** HTTP router directly opened `db.get_conn()` and executed raw `UPDATE vaults` SQL, bypassing `database/repositories/vaults.py`. | **Fixed in this review** (+ AST guard test) |
| **CQ-02** | **High** | Pre-existing (`main`) | `static/js/trackstats.js:170` (`renderTrackStatsView`) | **Mega-function (1,057 LOC, CC=387):** Single function builds APL, Chop a Tree, and Universal dashboards, KPIs, sub-tabs, and tables with repeated row/card templates (`L779-817`, `L1083-1187`). High regression risk on UI edits. | Deferred (P1) |
| **CQ-03** | **Medium** | Refactored | `backend/routers/accounts.py:214-236` & `backend/routers/fleet.py:47-69` | **Duplicated RBAC/quota logic:** Member expiry, zero-quota, and active-tab capacity enforcement duplicated verbatim across two routers. | **Fixed in this review** (`enforce_member_tab_quota`) |
| **CQ-04** | **Medium** | Refactored | `backend/routers/proxies.py:102-148`, `database/repositories/profiles.py:37-81`, `backend/services/state_service.py:93-110`, `static/js/games/apl.js:225-307` | **Confirmed intra-module duplications:** 3× proxy ownership guard, 2× 14-field SQL tuple in `save_profile`, 2× gateway GB/quota computation, and 3× equipped/unopened usage push in `apl.js`. | **Fixed in this review** |
| **CQ-05** | **Medium** | Introduced in Phase 1 | `static/js/state.js:7-18` vs `static/js/components.js:56-67` | **Duplicated & divergent utility + dead export:** Phase 1 copied `loadVisibleTiers()` into `_loadInitialVisibleTiers()` in `state.js` without the `ALL_TIERS.includes(t)` filter, leaving `components.js:loadVisibleTiers()` completely dead. | **Fixed in this review** (single source in `state.js`, re-exported by `components.js`) |
| **CQ-06** | **Medium** | Refactored | `backend/routers/{accounts,fleet,remote}.py`, `backend/services/{hot_reload,remote}_service.py` | **Encapsulation leak (`rt.fleet._*`):** 5 backend modules read private underscore attributes/methods of `worker.FleetManager` (`_remote_account_ids`, `_naath_account_ids`, `_remote_node_dead_timeout`, `_remote_pending_failover`, `_remote_failover_count`, `_settings_luau_header`, `_inspect_rove_json_summary`). | Deferred (P2) |
| **CQ-07** | **Medium** | Refactored | `app.py:26,32`, `static/js/trade.js:40-46` | **Hidden import-time side effects & stale export:** `import app` eagerly invokes `create_app()` → `init_runtime()` (touching `data/` & SQLite) and freezes `app.INGEST_TOKEN` (stale after token rotation). `import "./trade.js"` mutates `store.tradeFiltersByMode` as a side effect. | Deferred (P2) |
| **CQ-08** | **Medium** | Pre-existing + Refactored | `backend/routers/{proxies,accounts,fleet,trade}.py` & `backend/services/` | **Uneven router/service separation & low router test coverage:** 8/14 routers bypass services; `proxies.py` (13.6%), `fleet.py` (15.6%), `trade.py` (16.3%), `accounts.py` (24.4%), and `remote_service.py` (14.8%) have low automated statement coverage. | Deferred (P1/P2) |
| **CQ-09** | **Medium** | Refactored | `backend/logging_config.py`, `backend/websocket.py:34`, `backend/exceptions.py:21`, `backend/routers/*.py` | **Incomplete logging adoption & coarse exception handling:** `get_logger()` had only 1 caller (`exceptions.py`), `websocket.py` silently swallowed unexpected exceptions *(fixed)*, `exceptions.py` echoes raw `str(exc)` on 500, and 4 CRUD routers catch broad `Exception` → HTTP 400. | Partially fixed (`websocket.py`); remainder Deferred (P2) |
| **CQ-10** | **Medium** | Pre-existing (`main`) | `worker.py:1599-1767` vs `vps_worker.py:262-425` | **Duplicated embedded Luau hot-reload bridge (~165 LOC each):** Nearly identical Luau polling/teardown bootstrap code is maintained separately in `worker.py` and `vps_worker.py`. | Deferred (P2) |
| **CQ-11** | **Medium** | Refactored docs | `REFACTOR_REPORT.md`, `KNOWN_ISSUES.md`, `ARCHITECTURE.md` | **Documentation drift:** `REFACTOR_REPORT.md` still states 39 backend modules (actual: 41 `.py` files / 37 non-`__init__` modules), 23 tests (actual: 36), 8,553 JS LOC (actual: 8,484), "Confirmed Regressions: None" (5 frontend regressions were found & fixed in `33b86f3`), and unverified Rust tests (`cargo test` passed 6/6). `KNOWN_ISSUES.md` overstates KI-04 as fully resolved despite `app.py:26`. `ARCHITECTURE.md` states `db.py` exports 66 functions (actual `db.__all__`: 72 symbols — 4 constants + 68 callables). | Documented here; sync in P3 |
| **CQ-12** | **Low** | Pre-existing + Refactored | `static/js/*.js` (50 unused exports; 10 pre-existing dead fns), `backend/runtime.py:107` (`reset_runtime`), 7 files with `os.environ`/`os.getenv`, `backend/services/trackstats_service.py:21` | **Dead/over-exported JS surface, scattered env config, unbounded `_TRACK_HISTORY`:** 10 legacy functions from `main` (`connectUrnetwork`, `syncUrnetwork`, `disconnectUrnetwork`, `provisionUrnetwork`, `spawnDemoFleet`, `clearDemoFleet`, `runNaathBench`, `downloadRove`, `submitRedeemKey`, `generateLicenseKeys`) have 0 callers in `index.html` or JS; 40 internal JS helpers are over-exported; env lookups are spread across 7 files (`ROVE_PANEL_PORT` read twice); `_TRACK_HISTORY` lacked a clear/prune helper *(added `clear_track_history()` in this review)*. | Partially fixed; remainder Deferred (P3) |

---

## 4. Recommended Improvements

### A. Low-Risk, Behavior-Preserving Cleanups Applied in This Review

All changes below preserve 100% existing HTTP/WebSocket/DB/UI contracts and were verified by the full automated regression suite + live API diff against `main`:

1. **Eliminated router→SQLite boundary violation (`CQ-01`):**
   - Added `update_vaults_proxy_region(vault_ids, mode, countries)` to `database/repositories/vaults.py` and re-exported it in `db.py`.
   - Replaced raw `db.get_conn()` / `UPDATE vaults ...` and removed unused `json` import in `backend/routers/proxies.py:select_smart_region_api`.
   - Added automated AST test `test_routers_do_not_bypass_repository_layer` in `tests/test_architecture_integrity.py`.
2. **Consolidated member tab-quota & expiry guard (`CQ-03`):**
   - Extracted `enforce_member_tab_quota(user, own_accounts, excluded_account_ids)` in `backend/dependencies.py` and used it in both `backend/routers/accounts.py:restart_single_account` and `backend/routers/fleet.py:start_fleet` (identical HTTP 403 messages and clamping behavior).
   - Added unit test `test_enforce_member_tab_quota` in `tests/test_architecture_integrity.py`.
3. **Deduplicated proxy access/ownership guard (`CQ-04`):**
   - Extracted `_require_proxy_access(request, user, proxy_id, require_owner_for_external=...)` in `backend/routers/proxies.py`, removing 3× repeated 404/403/owner checks across `rotate_proxy_api`, `patch_proxy`, and `remove_proxy`.
4. **Deduplicated `save_profile()` SQL parameter tuple (`CQ-04`):**
   - Extracted `common_params` once in `database/repositories/profiles.py:save_profile`, eliminating drift risk between `UPDATE` and `INSERT`.
5. **Deduplicated gateway quota calculation (`CQ-04`):**
   - Extracted `_gateway_quota_stats(meta)` in `backend/services/state_service.py` for SmartProxy and Premium gateways.
6. **Replaced silent WebSocket exception swallow with structured debug logging (`CQ-09`):**
   - Split `except WebSocketDisconnect: return` from `except Exception: logger.debug(..., exc_info=True)` in `backend/websocket.py` using `backend.logging_config.get_logger("websocket")`.
7. **Added `_TRACK_HISTORY` cleanup hook (`CQ-12`):**
   - Added `clear_track_history(account_id: int | None = None)` in `backend/services/trackstats_service.py` and verified it in `tests/test_architecture_integrity.py`.
8. **Consolidated `loadVisibleTiers` & `apl.js` usage recorder (`CQ-04`, `CQ-05`):**
   - Made `static/js/state.js` the single canonical home of `ALL_TIERS`, `DEFAULT_TIERS`, and `loadVisibleTiers()` (restoring `ALL_TIERS.includes(t)` filtering on initial load) and re-exported them from `static/js/components.js`.
   - Extracted local `recordUsage(row, details)` helper inside `static/js/games/apl.js:buildScopedTrackStats` (removing 26 LOC of repeated holder/usage assembly).
   - Added Node ESM assertions in `tests/test_frontend_parity.py`.

#### Verification Evidence (Post-Cleanup)
- `python -m compileall -q app.py db.py runtime_guards.py config.py vault.py proxy_bridge.py urnetwork.py worker.py trade_hub.py vps_worker.py colab_worker.py backend database tests` → **Exit code 0**
- `python -m unittest discover -s tests -v` → **Ran 36 tests in 11.945s — OK** (33 pre-existing + 3 new architecture/regression tests)
- `cargo test --workspace --offline` (in `naath-engine/`) → **6 passed; 0 failed**
- OpenAPI + live ASGI behavioral diff (`main` vs `refactoring`) → **71/71 OpenAPI paths exact match; 0 unintended behavioral diffs** (only the 3 intentional fixes for `main` bugs KI-02 & KI-06)
- Frontend static scope & DOM parity audit → **312/312 DOM IDs matched, 167/167 window handlers bound, 0 static scope leaks**

### B. Recommended Scoped Future Improvements (Not Applied Today)

1. **Decompose `renderTrackStatsView()` (`static/js/trackstats.js`)** into 3–4 focused renderer functions (`renderTrackStatsKpis`, `renderUniversalTrackStatsView`, `renderAplGameWindows`, `renderTrackStatsAccountsTable`) inside the same module or a companion `trackstats_views.js` — drastically cutting CC=387 without introducing new frameworks.
2. **Expand backend router & service test coverage** for the lowest-coverage endpoints (`backend/routers/proxies.py` 13.6%, `fleet.py` 15.6%, `trade.py` 16.3%, `accounts.py` 24.4%, `remote_service.py` 14.8%) using mocked `FleetManager`/`TradeHubManager` doubles.
3. **Expose public inspection methods on `FleetManager` (`worker.py`)** (e.g., `is_remote_account(aid)`, `is_naath_account(aid)`, `get_remote_failover_stats()`, `build_settings_luau_header()`, `parse_rove_json_summary()`) to eliminate all 5 `rt.fleet._*` encapsulation leaks cleanly.
4. **Centralize configuration in `config.py`** (including `ROVE_PANEL_HOST`, `ROVE_PANEL_PORT`, `NAATH_LOG_LEVEL`, and secret/key env defaults) so `app.py` and `backend/runtime.py` share a single source of truth for port/host settings.
5. **Truly close KI-04 & stale `app.INGEST_TOKEN`** by moving runtime creation to FastAPI lifespan or `uvicorn --factory backend.app_factory:create_app` (or module `__getattr__` in `app.py` for lazy backward-compatible attribute access when external callers no longer rely on eager bindings).
6. **Narrow broad `except Exception` → HTTP 400 catches** in `games.py`, `vaults.py`, `scripts.py`, and `profiles.py` to `(sqlite3.IntegrityError, ValueError)` and sanitize HTTP 500 responses in `backend/exceptions.py` (logging full tracebacks internally via `logger.exception` while returning a safe generic message).
7. **Share the embedded Luau hot-reload wrapper** between `worker.py` and `vps_worker.py` via a single template helper (e.g., in `runtime_guards.py` or a dedicated `luau_bridge.py`) once an automated Luau syntax/contract test harness is in place.
8. **Adopt `get_logger()` systematically** in `backend/` services and `vps_worker.py`, prune `_TRACK_HISTORY` on `delete_account`, and confirm with the product owner before deleting the 10 pre-existing dead legacy JS functions (`connectUrnetwork`, `spawnDemoFleet`, `submitRedeemKey`, etc.).
9. **Sync documentation** (`REFACTOR_REPORT.md`, `KNOWN_ISSUES.md`, `ARCHITECTURE.md`) whenever branch milestones close so module counts, test counts, and KI-04 status match reality.

---

## 5. Technical Debt Priorities

| Priority | Debt Item | Location(s) | Effort | Risk | Payoff |
|---|---|---|---|---|---|
| **P1 (Next Sprint)** | Decompose `renderTrackStatsView()` (1,057 LOC, CC=387) into modular sub-renderers | `static/js/trackstats.js` | Medium (0.5–1d) | Medium | Eliminates the single highest-complexity maintenance bottleneck in the entire repo |
| **P1 (Next Sprint)** | Raise automated test coverage on `proxies.py`, `fleet.py`, `trade.py`, `accounts.py`, `remote_service.py` from 14–24% to 65%+ with offline mocks | `tests/`, `backend/routers/*` | Medium (1d) | Low | Protects highest-churn business endpoints (quotas, trade routing, remote ingestion, proxy pools) |
| **P2 (Planned)** | Replace `rt.fleet._*` private accesses with public `FleetManager` methods & move thick orchestration out of `proxies.py`/`trade.py`/`fleet.py` into services | `worker.py`, `backend/routers/*`, `backend/services/*` | Medium (1d) | Medium | Restores true encapsulation and unlocks unit-testing fleet/trade routing without HTTP |
| **P2 (Planned)** | Eliminate eager `app.py:26` import side effects (`--factory` / lazy `__getattr__`) and move `tradeFiltersByMode` defaults into `state.js` | `app.py`, `backend/runtime.py`, `static/js/state.js`, `static/js/trade.js` | Small (0.5d) | Medium | Closes KI-04 completely, fixes stale `app.INGEST_TOKEN` after rotation, removes import-order fragility |
| **P2 (Planned)** | Deduplicate embedded Luau hot-reload wrapper between `worker.py` and `vps_worker.py` | `worker.py`, `vps_worker.py` | Medium (0.5d) | High *(live worker path)* | Prevents local vs VPS hot-reload protocol drift |
| **P2 (Planned)** | Centralize scattered env vars into `config.py`, narrow broad `except Exception` → 400 handlers, sanitize HTTP 500 detail, and prune `_TRACK_HISTORY` on account deletion | `config.py`, `backend/exceptions.py`, `backend/routers/*`, `backend/services/trackstats_service.py` | Small (0.5d) | Low | Cleaner ops config, prevents masking real server bugs as 400s, bounds memory growth |
| **P3 (Housekeeping)** | Owner sign-off to retire or re-wire 10 pre-existing dead legacy JS functions; trim unnecessary `export` keywords on 40 internal JS helpers; sync stale counts in `REFACTOR_REPORT.md`/`ARCHITECTURE.md`/`KNOWN_ISSUES.md`; standardize `logging` across workers | `static/js/*`, `vps_worker.py`, `*.md` | Small (0.5d) | Low | Reduces dead code noise and keeps docs and exports trustworthy |
