# NaathFarm — Regression Fix Report

- **Branch:** `refactoring` (local commits only; unmerged, unpushed)
- **Baseline Behavioral Reference:** `main` @ `8665e64c55451832dc9c0f63bd091acc713966fd` *(verified untouched)*
- **Source Audit:** [FUNCTIONAL_PARITY_REPORT.md](FUNCTIONAL_PARITY_REPORT.md)
- **Methodology:** Strict TDD (`Red → Minimal Surgical Fix → Green → Full Suite Re-Verification`) executed in priority order (`P0 → P1 → P2 → P3`) without adding new features, redesigning UI, or reverting the modular architecture.

---

## 1. Regression Fixes Summary

### QA-01 — `store.liveGphTracker` Initialized as Plain Object Instead of `Map`
- **Issue ID:** `QA-01`
- **Severity:** **P0 - Critical**
- **Root Cause:** When centralizing loose global variables from `main:static/app.js:1968` (`const liveGphTracker = new Map();`) into `static/js/state.js`, `liveGphTracker` was mistakenly typed as `{}` instead of `new Map()`. At runtime, `updateLiveGphTracker()` and `getAccountGph()` in `static/js/games/apl.js` invoked `store.liveGphTracker.get(...)`, immediately throwing `TypeError: store.liveGphTracker.get is not a function` during `renderOverview()`, `renderTrackStatsView()`, and `renderAll()`.
- **Files Changed:**
  - `static/js/state.js` (`L67`)
  - `tests/test_frontend_regressions.py` (`test_qa01_p0_live_gph_tracker_map_and_core_renderers`)
- **Fix Implemented:** Changed `liveGphTracker: {},` to `liveGphTracker: new Map(),` in `static/js/state.js`.
- **Test Results:**
  - **Before Fix (Red):** `FAIL` — `AssertionError: store.liveGphTracker must be a Map` (and `TypeError: store.liveGphTracker.get is not a function` at `static/js/games/apl.js:114`).
  - **After Fix (Green):** `PASS` — `test_qa01_p0_live_gph_tracker_map_and_core_renderers ... ok`; `renderOverview()`, `renderTrackStatsView()` (APL & Chop a Tree), and `renderAll()` execute cleanly.
- **Remaining Risks:** None (exact type parity with `main`).

---

### QA-02 — Missing ES Module Imports in `static/js/trackstats_modals.js`
- **Issue ID:** `QA-02`
- **Severity:** **P1 - High**
- **Root Cause:** During Phase 4 extraction of TrackStats modals from `static/js/trackstats.js` into `static/js/trackstats_modals.js`, the manually authored import block omitted three symbols used inside the moved functions: `patchHtmlKeepScroll` (lines 75, 129, 234), `ALL_TIERS` (lines 369–370), and `renderAplPillIcon` (lines 312, 321, 329, 337, 352). Because JavaScript resolves free identifiers at call time rather than parse time, `node --check` passed while runtime execution threw `ReferenceError`.
- **Files Changed:**
  - `static/js/trackstats_modals.js` (`L7-L8`)
  - `tests/test_frontend_regressions.py` (`test_qa02_p1_trackstats_modals_render_without_reference_error`)
- **Fix Implemented:** Added `ALL_TIERS` and `patchHtmlKeepScroll` to the `./components.js` import and `renderAplPillIcon` to the `./games/apl.js` import (preserving strictly acyclic Layer 3 → Layer 1/2 dependencies).
- **Test Results:**
  - **Before Fix (Red):** `FAIL` — `ReferenceError: patchHtmlKeepScroll is not defined` at `static/js/trackstats_modals.js:75` (and static scope audit flagged 10 leak sites across `patchHtmlKeepScroll`, `renderAplPillIcon`, and `ALL_TIERS`).
  - **After Fix (Green):** `PASS` — `test_qa02_p1_trackstats_modals_render_without_reference_error ... ok` (Average Breakdown, Equipped Usage, APL Inventory, and Chop a Tree Inventory modals all render expected HTML); static scope leak audit across all 21 ES modules dropped from `10` to `0`.
- **Remaining Risks:** None; zero circular imports verified by `test_es_module_graph_acyclic_and_complete`.

---

### QA-03 — `store.tradeFiltersByMode` Missing Baseline Default Filter Maps
- **Issue ID:** `QA-03`
- **Severity:** **P1 - High**
- **Root Cause:** In `main:static/app.js:7447-7451`, `tradeFiltersByMode` was initialized from `TRADE_FILTER_DEFS_BY_MODE` for `animepixel`, `choptree`, and `universal`. When state was moved to `static/js/state.js` (Layer 0) while `TRADE_FILTER_DEFS_BY_MODE` remained in `static/js/trade.js` (Layer 3), `store.tradeFiltersByMode` was left as `{}`. Consequently, all Auto-Trade filter chips rendered unchecked and `startTradeSweep()` sent empty item transfer filters unless manually clicked.
- **Files Changed:**
  - `static/js/trade.js` (`L39-L46`)
  - `tests/test_frontend_regressions.py` (`test_qa03_p1_trade_filters_prepopulated_with_baseline_defaults`)
- **Fix Implemented:** Populated `store.tradeFiltersByMode[mode]` directly from `TRADE_FILTER_DEFS_BY_MODE` at `static/js/trade.js` initialization (DRY single source of truth, zero circular imports).
- **Test Results:**
  - **Before Fix (Red):** `FAIL` — `AssertionError: animepixel defaults must be initialized` (`actual: undefined`).
  - **After Fix (Green):** `PASS` — `test_qa03_p1_trade_filters_prepopulated_with_baseline_defaults ... ok`; `animepixel`, `choptree`, and `universal` defaults match `main` and `renderTradeFilterChips()` renders `gs-chip active` chips immediately.
- **Remaining Risks:** None (requires `trade.js` to be loaded, which is always guaranteed by `main.js` → `websocket.js`/`bindings.js`).

---

### QA-04 — `Ctrl+K` Quick-Jump Targeted Non-Existent `#sidebarSearchInput`
- **Issue ID:** `QA-04`
- **Severity:** **P2 - Medium**
- **Root Cause:** When extracting top-level DOM event listeners into `static/js/events.js`, the `keydown` handler queried `document.getElementById("sidebarSearchInput")` instead of `document.getElementById("sidebarJumpInput")` (as defined in `static/index.html` and `main:static/app.js:1423`).
- **Files Changed:**
  - `static/js/events.js` (`L20`)
  - `tests/test_frontend_regressions.py` (`test_qa04_p2_ctrl_k_focuses_sidebar_jump_input`)
- **Fix Implemented:** Updated `document.getElementById("sidebarSearchInput")` → `document.getElementById("sidebarJumpInput")`.
- **Test Results:**
  - **Before Fix (Red):** `FAIL` — `AssertionError: Ctrl+K must focus #sidebarJumpInput` (`false !== true`).
  - **After Fix (Green):** `PASS` — `test_qa04_p2_ctrl_k_focuses_sidebar_jump_input ... ok`; DOM `getElementById()` parity across `main` vs `refactoring` is now `312/312` (`0` missing, `0` extra).
- **Remaining Risks:** None.

---

### QA-05 — Minor `store` Initializer Discrepancies vs `main:static/app.js`
- **Issue ID:** `QA-05`
- **Severity:** **P3 - Low**
- **Root Cause:** Five initial literals in `static/js/state.js` drifted from `main:static/app.js` (`copyCookieFormat: "cookie_only"` vs `"usn_pw_cookie"`, `tradeBankerMode: "vault"` vs `"panel"`, `tradeSelectedPlaceId: null` vs `127888232241302`, and missing `"results"` keys in `visibleAccountIdsByView` and `lastClickedAccountByView`).
- **Files Changed:**
  - `static/js/state.js` (`L73, L76, L77, L90, L92`)
  - `tests/test_frontend_regressions.py` (`test_qa05_p3_store_defaults_match_main_baseline`)
- **Fix Implemented:** Restored all 5 initial values in `static/js/state.js` to exact `main:static/app.js` defaults.
- **Test Results:**
  - **Before Fix (Red):** `FAIL` — `AssertionError: 'cookie_only' !== 'usn_pw_cookie'`.
  - **After Fix (Green):** `PASS` — `test_qa05_p3_store_defaults_match_main_baseline ... ok`.
- **Remaining Risks:** None.

---

## 2. Investigation of `PARTIAL` & `UNVERIFIED` Findings

### `PARTIAL` Findings Investigated
- **DELTA-01 (`KI-02` — `POST/PUT /api/vaults`):** Confirmed baseline `main` crashed with HTTP 400 (`'VaultPayload' object has no attribute 'proxy_mode'`) due to an accidental mid-class insertion of `FolderScriptPayload` in commit `35f4234`. Retaining the restored `VaultPayload` in `backend/schemas/vaults.py` preserves intended folder creation/editing without breaking any valid API contract.
- **DELTA-02 (`KI-06` — `PUT /api/admin/folder-script` with `profile_id`):** Confirmed baseline `main` crashed with HTTP 500 (`no such column: updated_at`) because `profiles` only has `created_at`. Retaining the fix in `database/repositories/profiles.py` restores intended Owner profile-script assignment without altering the database schema.

### `UNVERIFIED` Findings Investigated & Upgraded Where Safely Possible
- **Offline Worker, VPS Worker, Proxy Bridge & Trade Hub Logic:** Added `tests/test_worker_and_integrations.py` (4 isolated offline tests verifying `FleetManager` hot-reload hashing/Luau headers/JSON error parsing, `vps_worker.py` `runtime_guards` fatal/backoff wiring, `proxy_bridge.py` URL parsing/masking/sticky template expansion, and `TradeHubManager` status contract) → **4/4 PASS**.
- **Rust `naath-engine/` Workspace:** Executed `cargo test --workspace --offline` inside `naath-engine/` → **6/6 PASS** (`filter::tests`, `proxy::tests`, `transport::tests`, `vault::tests`; exit code 0).
- **Full Frontend View & Sub-Tab Render Coverage:** Added `test_full_frontend_views_and_tabs_render_smoke` in `tests/test_frontend_regressions.py` exercising all main views, APL `gwTab`s (`heroes`, `bag`, `pets`, `progress`), Chop a Tree `uniTab`s (`overview`, `eggs`, `items`, `resources`), Game Settings presets & Owner Scripts Studio, Proxies tabs, Auto-Trade, Owner Tools, and all 3 TrackStats modals → **PASS**.

---

## 3. Aggregate Verification Evidence

| Verification Suite | Command | Result |
|---|---|---|
| **Full Python & Node Regression Suite** | `python -m unittest discover -s tests -v` | **`Ran 33 tests in 12.295s — OK`** (0 failures, 0 errors) |
| **Offline Rust Workspace Tests** | `cargo test --workspace --offline` (in `naath-engine/`) | **`6 passed; 0 failed`** (exit code 0) |
| **Side-by-Side Live API & OpenAPI Diff** | `qa_api_diff.py` (`main` `8665e64` vs `refactoring`) | **`71/71` OpenAPI paths exact match; `81/84` probes identical** (3 deltas are `KI-02` & `KI-06`) |
| **Independent Frontend Static Scope Audit** | `qa_frontend_audit.py` | **`312/312` DOM IDs exact match; `167/167` inline handlers bound; `0` static scope leaks** |
| **Independent 25-Case Mock-DOM Render Smoke** | `qa_frontend_runtime_smoke.mjs` | **`25/25 passed, 0 failed`** |

---

## 4. Remaining Risks

1. **Live Interactive Browser Verification (Unverified Offline):** All 21 ES modules and 10 CSS modules were verified via Node v24 mock-DOM smoke tests, `node --check`, static scope analysis, and byte-exact CSS comparison, but not yet opened in a real desktop Chromium/Firefox instance. A quick manual click-through on `http://127.0.0.1:8080` is recommended prior to merging `refactoring` into `main`.
2. **Live External Integrations (Unverified Offline):** Live Roblox authentication/sessions, upstream proxy/URnetwork probes, and live multi-banker Auto-Trade sweeps were intentionally excluded from automated testing. All core external integration modules (`proxy_bridge.py`, `urnetwork.py`, `trade_hub.py`, `vault.py`, `config.py`, `colab_worker.py`, `naath-engine/`) have **0 bytes diff** vs `main`.
3. **Standalone `vps_worker.py` Deployment Packaging:** `vps_worker.py` imports `runtime_guards.py` (alongside existing imports of `config.py` and `proxy_bridge.py`). Deploying from git pulls it automatically; manual single-file copying to a VPS must include `runtime_guards.py`.
4. **Branch Naming (`QA-06`):** Candidate branch is `refactoring` rather than `refactor/architecture`; rename or merge from `refactoring` when ready.
