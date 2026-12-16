# NaathFarm — Independent Functional Parity Audit Report (Re-Audited Post-Fix)

- **Auditor Role:** Independent Senior QA Engineer
- **Baseline Branch & Commit:** `main` @ `8665e64c55451832dc9c0f63bd091acc713966fd` *(verified untouched)*
- **Candidate Branch:** `refactoring` *(note: repository uses branch name `refactoring` rather than `refactor/architecture`; initial audit at `66f814c` returned `FAIL`, re-audited after surgical regression fixes)*
- **Safety Constraints Respected:** Zero live Roblox sessions, real credentials, or production databases touched; no branch merge; no remote push.
- **Final Recommendation:** **`CONDITIONAL PASS`** *(0 confirmed regressions remaining; 33/33 Python+Node automated parity/regression tests passing, 6/6 Rust `naath-engine` tests passing offline; conditional solely on a brief user smoke check in a live desktop browser and live Roblox/proxy runtime which were intentionally excluded from offline QA)*

---

## 1. Executive Summary

An independent, side-by-side verification compared a clean `git archive` export of `main` (`8665e64`) against candidate `refactoring`. The initial audit (`66f814c`) rejected the candidate (`FAIL`) after discovering **1 P0 Critical**, **2 P1 High**, **1 P2 Medium**, and **1 P3 Low** frontend ES-module regressions (**QA-01** through **QA-05**).

All 5 confirmed code regressions were fixed in priority order (`P0 → P3`) using TDD reproduction tests in `tests/test_frontend_regressions.py` (see `REGRESSION_FIX_REPORT.md`), and previously `UNVERIFIED` offline worker, proxy-bridge, trade-hub, and Rust `naath-engine` units were verified via isolated tests (`tests/test_worker_and_integrations.py` and `cargo test --workspace --offline`).

### Post-Fix Audit Scorecard
- **Backend FastAPI (`app.py` + `backend/`):** **PASS** (71/71 OpenAPI paths / 82 HTTP routes + `/ws`; 81/84 live side-by-side probes identical; 3 deltas are transparently documented repairs of pre-existing `main` 400/500 crashes).
- **Database (`db.py` + `database/`):** **PASS** (13/13 tables, 0 column diffs vs `main` 2x-init, exact index parity, all 66 `db.*` functions preserved, cross-version `main → refactoring` SQLite + AES-256-GCM read/decrypt verified).
- **Frontend HTML & CSS (`static/index.html`, `static/styles.css`, `static/css/`):** **PASS** (HTML differs only by `<script type="module">`; concatenated `static/css/*.css` is 100% byte-for-byte identical at `105,102` bytes).
- **Frontend JavaScript ES Modules (`static/js/`):** **PASS** (All 5 regressions QA-01 through QA-05 resolved & TDD-verified; 312/312 `getElementById()` IDs exact match; 167/167 inline handlers bound; 0 static scope leaks across all 21 ES modules; 25/25 live Node mock-DOM view/tab/modal render checks passing).
- **Workers, Proxy Bridge, Trade Hub & Rust `naath-engine/` (Offline Units):** **PASS** (`4/4` offline Python worker/integration tests passing; `6/6` Rust `cargo test --workspace --offline` tests passing; `0` diff in `config.py`, `vault.py`, `proxy_bridge.py`, `urnetwork.py`, `trade_hub.py`, `colab_worker.py`, `naath-engine/`).

---

## 2. Severity-Classified Findings Status

### Previously Confirmed Regressions (All Code Regressions Now Resolved)

| ID | Severity | Location | Status | Resolution & Post-Fix Verification |
|---|---|---|---|---|
| **QA-01** | **P0 - Critical** | `static/js/state.js:67` | **RESOLVED (`PASS`)** | Changed `liveGphTracker: {}` → `new Map()`. `test_qa01_p0_live_gph_tracker_map_and_core_renderers` flipped `FAIL → PASS`; `renderOverview()`, `renderTrackStatsView()`, and `renderAll()` execute cleanly. |
| **QA-02** | **P1 - High** | `static/js/trackstats_modals.js:7-8` | **RESOLVED (`PASS`)** | Imported `ALL_TIERS`, `patchHtmlKeepScroll` from `./components.js` and `renderAplPillIcon` from `./games/apl.js`. `test_qa02_p1_trackstats_modals_render_without_reference_error` flipped `FAIL → PASS`; static scope leak count dropped `10 → 0`. |
| **QA-03** | **P1 - High** | `static/js/trade.js:39-46` | **RESOLVED (`PASS`)** | Initialized `store.tradeFiltersByMode` from `TRADE_FILTER_DEFS_BY_MODE` (`animepixel`, `choptree`, `universal`). `test_qa03_p1_trade_filters_prepopulated_with_baseline_defaults` flipped `FAIL → PASS`; default filter chips render active. |
| **QA-04** | **P2 - Medium** | `static/js/events.js:20` | **RESOLVED (`PASS`)** | Fixed `#sidebarSearchInput` → `#sidebarJumpInput`. `test_qa04_p2_ctrl_k_focuses_sidebar_jump_input` flipped `FAIL → PASS`; DOM `getElementById()` parity is now `312/312` (`0` diffs). |
| **QA-05** | **P3 - Low** | `static/js/state.js:73-92` | **RESOLVED (`PASS`)** | Aligned `copyCookieFormat: "usn_pw_cookie"`, `tradeBankerMode: "panel"`, `tradeSelectedPlaceId: 127888232241302`, and added `"results"` key to `visibleAccountIdsByView` / `lastClickedAccountByView`. `test_qa05_p3_store_defaults_match_main_baseline` flipped `FAIL → PASS`. |
| **QA-06** | **P3 - Low** | Git branch metadata | **NOTED (Non-Code)** | Candidate branch is named `refactoring` in git rather than `refactor/architecture`. Documented for traceability; no functional impact. |

### Investigated `PARTIAL` Intentional Deltas (Pre-Existing Baseline Crashes Repaired)

| ID | Area | Main Behavior (`8665e64`) | Refactor Behavior | Investigation Conclusion |
|---|---|---|---|---|
| **DELTA-01** (`KI-02`) | `POST /api/vaults`, `PUT /api/vaults/{vault_id}` | HTTP 400 (`'VaultPayload' object has no attribute 'proxy_mode'`) | HTTP 200 (`{"id": ...}` / `{"ok": true}`) | Baseline `VaultPayload` was accidentally split by `FolderScriptPayload` in commit `35f4234`. Restoring fields preserves intended feature behavior without altering valid contracts. Retain fix. |
| **DELTA-02** (`KI-06`) | `PUT /api/admin/folder-script` (`profile_id` scope) | HTTP 500 (`sqlite3.OperationalError: no such column: updated_at`) | HTTP 200 (`{"ok": true, "scope": "profile", ...}`) | `profiles` table never had an `updated_at` column. Removing the invalid column reference restores intended Owner default-profile script assignment without altering schema. Retain fix. |
| **DELTA-03** (`KI-01`) | Fresh SQLite DB `init_db()` | 1st `init_db()` dropped `vaults.script_id` until 2nd `init_db()` | Single `init_db()` creates all 13 tables with `vaults.user_id` & `vaults.script_id` intact | Schema matches `main` 2x-init with 0 column diffs; legacy pre-`user_id` DB migration verified non-destructive. Retain fix. |

---

## 3. Complete Functional Parity Matrix (Post-Fix)

| Feature | Main | Refactor | Status | Evidence |
|---|---|---|---|---|
| **Static Index HTML Serving (`GET /`)** | `app.py:index` + `static/index.html` | `backend/routers/pages.py:index` + `static/index.html` | **PASS** | Only line 2092 changed (`<script type="module" src="/static/js/main.js?v=20261217r1">`); HTTP 200 + `Cache-Control: no-store`. |
| **OpenAPI Route Surface (82 HTTP + `/ws`)** | 71 OpenAPI paths (82 ops) + `/ws` | 14 `APIRouter`s + `backend/websocket.py` | **PASS** | Side-by-side `app.openapi()` diff: `main=71, refactoring=71`, **0 diffs**. |
| **Unauthenticated Guards (`GET /api/state`, `/ws`)** | `app.py:_require_user`, `websocket_endpoint` | `backend/dependencies.py`, `backend/websocket.py` | **PASS** | HTTP 401 on `/api/state`, `needs_setup=True` on `/api/auth/me`, WS close `4401`. |
| **Owner First-Run Setup & Login/Logout** | `app.py:setup_owner_account`, `login_user`, `logout_user`, `owner_login`, `owner_logout` | `backend/routers/auth.py` + `backend/services/auth_service.py` | **PASS** | All 7 auth probes match `main` status codes and response keys 100%. |
| **Member Gmail Registration & License Key Redemption** | `app.py:register_member`, `redeem_key_api` | `backend/routers/auth.py` + `database/repositories/users.py` | **PASS** | Non-Gmail 400, Gmail 200, Gmail login 200, redeem 200, duplicate redeem 400 match 100%. |
| **RBAC & Member Privacy Isolation (`/api/state`, `/ws`)** | `app.py:build_state_snapshot`, `_require_owner` | `backend/services/state_service.py`, `backend/dependencies.py` | **PASS** | Exact key-by-key match for Owner & Member `/api/state` and `/ws`; member 403 guards verified. |
| **Admin User & License Key Management** | `app.py:admin_*` | `backend/routers/admin.py` + `database/repositories/users.py` | **PASS** | `GET /api/admin/users`, `POST/GET/DELETE /api/admin/keys`, `GET /api/admin/games` match 100%. |
| **Game Catalog CRUD & Auto-Profile Creation** | `app.py:*_game_api` | `backend/routers/games.py` + `database/repositories/games.py` | **PASS** | `POST/PUT/PATCH toggle/DELETE /api/games` match 100%. |
| **Folder (Vault) CRUD (`POST/PUT/DELETE /api/vaults`)** | `app.py:*_vault_api` *(broken `VaultPayload` KI-02)* | `backend/routers/vaults.py` + `backend/schemas/vaults.py` | **PARTIAL** | `DELETE` matches 200; `POST/PUT` intentionally repaired from `main`'s HTTP 400 crash to HTTP 200 (`DELTA-01` / `KI-02`). |
| **Accounts CRUD, Bulk Import, Cookie Export, Issues Cleanup** | `app.py:*_account*` | `backend/routers/accounts.py` + `backend/services/account_service.py` | **PASS** | All 8 live account endpoints (`create`, `bulk`, `export-cookies`, `patch`, `logs`, `stop`, `issues`) match 100%. |
| **Scripts CRUD & Folder-Level Active Script Override** | `app.py:*_script`, `assign_folder_script_api` *(KI-06)* | `backend/routers/scripts.py` + `database/repositories/{scripts,profiles}.py` | **PARTIAL** | Script CRUD & folder override match 200; profile-scoped override intentionally repaired from `main`'s HTTP 500 to HTTP 200 (`DELTA-02` / `KI-06`). |
| **Launch Profiles CRUD** | `app.py:*_profile` | `backend/routers/profiles.py` + `database/repositories/profiles.py` | **PASS** | `POST/PUT/DELETE /api/profiles` match 100%. |
| **Proxy Pool, SmartProxy & Premium Gateway Config APIs** | `app.py:*_proxy*`, `*_smart_gateway*`, `*_premium_gateway*` | `backend/routers/proxies.py` + `backend/services/proxy_service.py` | **PASS** | All 12 non-network proxy/gateway endpoints match 100%. |
| **Game Settings (Global, Per-Folder Override, Reset, Inherit)** | `app.py:*_game_settings_api` | `backend/routers/game_settings.py` + `database/repositories/settings.py` | **PASS** | Global/folder GET/PUT, reset, `inherit_global=true`, and `No Script (AFK Only)` detection match 100%. |
| **Remote VPS/Colab Push, Poll & Ingest Token Rotation** | `app.py:*_remote_*` | `backend/routers/remote.py` + `backend/services/remote_service.py` + `backend/runtime.py` | **PASS** | Push/poll/info + token rotation (old 401, new 200) match 100%. |
| **Live Hot-Reload (`internal` & `remote` check/pull + `noscript_0`)** | `app.py:internal_hot_*`, `remote_hot_*` | `backend/routers/remote.py` + `backend/services/hot_reload_service.py` | **PASS** | Localhost 403, `sv`/`gv` hashes, `want=both`/`want=settings`, and `noscript_0` stub match 100%. |
| **Auto-Trade Hub API Validation & Offline Coordinator** | `app.py:*_trade_*` + `trade_hub.py` | `backend/routers/trade.py` + unchanged `trade_hub.py` | **PASS** | Status/stop/validation match 100%; `test_trade_hub_offline_status_contract` passing; `trade_hub.py` has 0 diff. |
| **Fleet Demo Spawn/Clear & Stop APIs** | `app.py:spawn_demo_fleet`, `clear_demo_fleet`, `stop_fleet` | `backend/routers/fleet.py` | **PASS** | Demo spawn (`auto_start=False`), clear, and fleet stop match 100%. |
| **SQLite Schema, Migrations, `db.py` Façade & Encryption Compat** | `db.py` (13 tables, 66 functions) + `vault.py` | `database/` + `db.py` façade + unchanged `vault.py` | **PASS** | 13/13 tables, 0 column diffs, exact index, all 66 functions, `main → refactoring` AES-256-GCM DB read/decrypt verified, legacy upgrade verified. |
| **CSS Layout, Theme, Animations & Cascade Order** | `static/styles.css` (4,684 lines) | `static/styles.css` manifest + 10 `static/css/*.css` | **PASS** | Concatenated CSS matches `main:static/styles.css` **byte-for-byte** (`105,102` bytes). |
| **Frontend API URL Wiring (59 endpoints) & DOM IDs (312 IDs)** | `static/app.js` | `static/js/*.js` | **PASS** | 59/59 API URLs and 312/312 `getElementById()` IDs match `main` with 0 diffs. |
| **Inline HTML & Template Event Handlers (167 handlers)** | Global functions in `static/app.js` | `static/js/bindings.js` | **PASS** | 167/167 inline `on*=` handler identifiers bound on `window`; 0 unbound suspects. |
| **Frontend Overview & Results Dashboard Rendering (APL + Chop a Tree)** | `renderOverview`, `renderTrackStatsView`, `renderAll` | `dashboard.js`, `trackstats.js`, `games/apl.js`, `games/choptree.js`, `state.js` | **PASS** | **QA-01 fixed:** `store.liveGphTracker` is now `new Map()`; `test_qa01` + `test_full_frontend_views_and_tabs_render_smoke` (all APL `gwTab`s & ChopTree `uniTab`s) pass cleanly. |
| **Frontend TrackStats Interactive Modals (Avg Breakdown, Equipped Usage, Full Inventory)** | `openAvgBreakdownModal`, `openEquippedUsageModal`, `openInvModal` | `static/js/trackstats_modals.js` | **PASS** | **QA-02 fixed:** Missing imports restored; `test_qa02` verifies HTML rendering of all 3 modals for APL & Chop a Tree; 0 static scope leaks. |
| **Frontend Auto-Trade Filter Defaults & Banker Mode Init** | `tradeFiltersByMode`, `tradeBankerMode`, `tradeSelectedPlaceId` | `static/js/state.js` + `static/js/trade.js` | **PASS** | **QA-03 & QA-05 fixed:** `store.tradeFiltersByMode` populated from `TRADE_FILTER_DEFS_BY_MODE`, `tradeBankerMode="panel"`, `tradeSelectedPlaceId=127888232241302`; `test_qa03` & `test_qa05` pass. |
| **Frontend Global Keyboard Shortcut (`Ctrl+K` Quick-Jump)** | `#sidebarJumpInput` focus/select | `static/js/events.js:20` | **PASS** | **QA-04 fixed:** Targets `#sidebarJumpInput`; `test_qa04` verifies `preventDefault()`, `focus()`, and `select()`. |
| **Frontend Accounts, Vaults, Game Settings, Proxies, Owner Tools UI** | `static/app.js` | `accounts.js`, `settings.js`, `settings_schema.js`, `proxies.js`, `owner_tools.js`, `auth.js` | **PASS** | 25/25 live Node mock-DOM render cases + `test_full_frontend_views_and_tabs_render_smoke` passing. |
| **Configuration & Environment Variables (20 baseline vars)** | `config.py`, `app.py`, `worker.py`, `vps_worker.py`, `colab_worker.py` | `config.py`, `backend/runtime.py`, `runtime_guards.py`, `worker.py`, `vps_worker.py`, `colab_worker.py` | **PASS** | All 20 baseline env vars verified present (`NAATH_LOG_LEVEL` added optionally). |
| **Module Imports, Circular Dependencies & Unused Imports** | Monolithic root files | `backend/`, `database/`, `runtime_guards.py`, `static/js/` | **PASS** | 0 circular imports (Python & JS), 0 unused top-level Python imports, 0 JS static scope leaks. |
| **Worker, VPS Worker & Proxy Bridge Offline Logic** | `worker.py`, `vps_worker.py`, `proxy_bridge.py` | `worker.py`, `vps_worker.py`, `runtime_guards.py`, unchanged `proxy_bridge.py` | **PASS** | `tests/test_worker_and_integrations.py` (4/4 passing): hot-reload hashes, Luau header, JSON error parser, fatal-error/OOM backoff wiring, proxy URL parser & sticky gateway template expansion verified. |
| **Rust `naath-engine/` Workspace** | `naath-engine/` | Identical (`0` git diff) | **PASS** | `cargo test --workspace --offline` compiled cleanly and passed **6/6** unit tests (`filter`, `proxy`, `transport`, `vault`). |
| **Live Roblox Sessions, Cookie Checks & Remote VPS Execution** | `worker.py`, `vps_worker.py` | `worker.py`, `vps_worker.py` | **UNVERIFIED** | Intentionally excluded (no live Roblox sessions, real cookies, or remote VPS hosts executed). |
| **Live External Proxy Probes, URnetwork API & Live Auto-Trade Sweeps** | `proxy_bridge.py`, `urnetwork.py`, `trade_hub.py` | Identical (`0` git diff) | **UNVERIFIED** | Intentionally excluded (no live external network/Roblox server calls). Zero bytes changed vs `main`. |
| **Interactive Desktop Browser Visual Click-Through** | Desktop browser against `static/app.js` | Desktop browser against `static/js/main.js` | **UNVERIFIED** | Verified via Node v24 mock-DOM rendering (25/25), HTML diff, and byte-exact CSS parity, not a live Chromium window. |

---

## 4. Final Recommendation

**Recommendation: `CONDITIONAL PASS`**

- **Zero confirmed regressions remain** (`33/33` automated Python + Node regression/parity tests passing; `6/6` Rust `naath-engine` tests passing offline; `71/71` OpenAPI paths exact match; `105,102/105,102` CSS bytes exact match; `312/312` DOM IDs exact match; `0` circular imports and `0` JS scope leaks).
- **Condition before merging `refactoring` → `main`:** Run one brief manual smoke test in a real desktop browser against `uvicorn app:app --host 127.0.0.1 --port 8080` (confirming login, Overview, APL & Chop a Tree Results + modals, Auto-Trade chips, Game Settings, and `Ctrl+K` visually work with zero browser console errors), and if deploying `vps_worker.py` by copying individual files rather than pulling the git repo, include `runtime_guards.py` alongside `config.py` and `proxy_bridge.py`.
