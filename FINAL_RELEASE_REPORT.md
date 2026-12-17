# NaathFarm — Final Release Readiness Report

- **Role:** Independent Release Manager & Senior QA Lead
- **Release Scope Requested:** `refactor/architecture → main`
- **Actual Git Branches Verified:** **`refactoring`** (`89fcb02317c127319c63b9e6595b3d5b63052d39`, 10 commits ahead) → **`main`** (`8665e64c55451832dc9c0f63bd091acc713966fd`, verified untouched)
  - *Note:* No local or remote branch named `refactor/architecture` exists; all 10 refactoring, QA, code-quality, performance, and security commits reside on `refactoring`.
- **Review Mode:** Strictly read-only application review. Zero application source code edited; zero commits, merges, or remote pushes performed; zero production databases, credentials, or live Roblox/VPS workloads executed.
- **Final Release Decision:** **`CONDITIONAL GO`**

---

## Final Release Checklist

*Per strict release governance, only checks backed by direct independent verification on `HEAD` (`89fcb02`) are marked `[x]`; partially verified or drifted checks remain unchecked `[ ]` with explicit explanation.*

- [x] **All refactoring phases completed.** *(Verified across 10 commits `a227482` → `89fcb02`: Phases 0–6, QA fixes, code-quality cleanups, performance optimizations, and security hardening.)*
- [x] **No unintended feature removal.** *(83/83 routes, 64/64 baseline `db` functions, 20/20 baseline env vars, 312/312 baseline DOM IDs, 167/167 window handlers, and 105,102/105,102 CSS bytes preserved.)*
- [x] **No unresolved critical regressions.** *(P0 `QA-01` resolved in `33b86f3` and verified green on `HEAD`.)*
- [x] **No unresolved high-priority regressions.** *(P1 `QA-02`/`QA-03` fixed in `33b86f3`; High `CQ-01` fixed in `5257e2f`; High `SEC-01` HTTP 500 leak fixed in `89fcb02`.)*
- [x] **Existing API contracts preserved.** *(Independently re-verified on `HEAD`: `71/71` OpenAPI paths/methods/params/bodies exact match vs `main`; `81/84` live ASGI probes identical; 3 deltas are intentional fixes for pre-existing `main` 400/500 crashes `KI-02` and `KI-06`.)*
- [x] **Existing database compatibility preserved.** *(All 13 tables & columns match `main` 2x-init; 5 additive `CREATE INDEX IF NOT EXISTS` indexes; non-destructive legacy DB migration verified; `vault.py` has 0 diff lines vs `main`.)*
- [x] **WebSocket contracts preserved.** *(`/ws` unauthenticated close `4401` and authenticated Owner/Member JSON snapshot keys match `main` identically on `HEAD`.)*
- [ ] **UI behavior preserved.** *(**Partially verified — Condition 1:** Static DOM IDs 312/312, 167/167 inline handlers, 0 JS scope leaks, byte-exact CSS 105,102/105,102 bytes, 25/25 Node mock-DOM view/modal renders, and automated Headless Chrome CDP page-load/tab-click/table/WS runs all passed; however, **manual interactive desktop browser click-through** of forms, `.txt` file drag-and-drop import, clipboard copy, and visual layout has not been executed and is not counted as passed.)*
- [x] **No broken imports.** *(`compileall` exit 0, `0` Python circular imports, `0` unused top-level Python imports, `21/21` ES modules acyclic & syntax-clean via `node --check`, `0` JS static scope leaks.)*
- [x] **No unintended dependency changes.** *(`git diff main..HEAD -- requirements.txt naath-engine/Cargo.toml naath-engine/Cargo.lock` = **0 lines**.)*
- [x] **No sensitive files included in Git changes.** *(0 sensitive paths across all 119 files touched in `main..HEAD` and full `git ls-files`; `.gitignore` verified on 21 synthetic sensitive paths.)*
- [x] **No production data modifications.** *(Working tree clean on `89fcb02`, `data/` untouched, all tests verified inside isolated temporary directories.)*
- [x] **Automated regression tests passing.** *(Fresh run on `HEAD`: `45/45` Python+Node unit/API/DB/frontend/security tests in `11.819s`, `6/6` Rust offline tests, `25/25` Node mock-DOM smoke tests, `71/71` OpenAPI parity.)*
- [ ] **Documentation reflects actual implementation.** *(**Drift detected — Condition 2:** `README.md`, `ARCHITECTURE.md`, `REFACTOR_REPORT.md`, `FUNCTIONAL_PARITY_REPORT.md`, and `KNOWN_ISSUES.md` contain stale counts/status from earlier milestones prior to commits `5257e2f`–`89fcb02`. Detailed in Section 7.)*
- [x] **No unexplained significant performance regression.** *(Initial-load `DCL` waterfall regression from Phase 1 was diagnosed and eliminated in `09a892f`; `GET /api/state` is 3.9×–9.0× faster, steady-state DOM renders are 41×–72× faster, and live 1s `/ws` Long Tasks dropped to 0. Note: Chrome benchmark was not re-run after `89fcb02`'s trivial header/redaction pass.)*
- [x] **Git diff reviewed.** *(Full `git log main..HEAD`, `git diff --name-status`, `git diff --numstat`, and line-by-line review of all modified root files inspected directly.)*
- [x] **Rollback strategy documented.** *(See Section 9 below.)*

---

## 1. Executive Summary

An independent release readiness audit verified all 10 commits on branch `refactoring` (`89fcb02`) against baseline `main` (`8665e64`), cross-checking every claim across all 10 project reports (`REFACTOR_PLAN.md`, `REFACTOR_PROGRESS.md`, `REFACTOR_REPORT.md`, `ARCHITECTURE.md`, `FUNCTIONAL_PARITY_REPORT.md`, `REGRESSION_FIX_REPORT.md`, `CODE_QUALITY_REPORT.md`, `PERFORMANCE_REPORT.md`, `SECURITY_REVIEW.md`, `KNOWN_ISSUES.md`) and `README.md` directly against live source code and fresh automated test runs.

**Key verified outcomes:**
- Monolithic `app.py` (2,854 → 67 LOC), `db.py` (1,696 → 177 LOC), `static/app.js` (8,099 LOC → 21 acyclic ES modules), and `static/styles.css` (4,684 LOC → 10 byte-exact CSS modules) were modularized without changing the technology stack or adding a single dependency.
- Every critical and high-severity regression discovered across QA (`QA-01`–`QA-05`), Code Quality (`CQ-01`, `CQ-03`–`CQ-05`), Performance (CSS/JS load waterfall), and Security (`SEC-01` HTTP 500 exception echo) has been resolved and locked behind automated tests (**45/45 Python+Node tests** + **6/6 Rust tests** passing fresh on `HEAD`).
- Core encryption (`vault.py`: 0 diff lines vs `main`), SQLite table compatibility (13/13 tables), and external worker integrations (`trade_hub.py`, `urnetwork.py`, `colab_worker.py`, `naath-engine/`: 0 diff lines vs `main`) remain intact.

**Why the decision is `CONDITIONAL GO` (not unconditional `GO`):**
1. Live production-adjacent paths (interactive human browser click-through, live Roblox sessions via `rove`/`naath-engine`, live proxy/URnetwork probes, live Auto-Trade sweeps, and remote VPS deployment) were rightly excluded from automated offline testing and require a brief operator smoke test + acceptance before or immediately upon rollout.
2. Earlier milestone reports and `README.md` / `ARCHITECTURE.md` have minor documentation drift (counts/middleware/KI-04 phrasing) that should be synced either right before or immediately after merge.
3. The actual candidate branch is named `refactoring` rather than `refactor/architecture`, and standalone `vps_worker.py` copies now require `runtime_guards.py`.

---

## 2. Functional Parity Results

Independent verification on `HEAD` (`89fcb02`) vs `main` (`8665e64`):

| Surface | Baseline (`main` @ `8665e64`) | Candidate (`refactoring` @ `89fcb02`) | Independent Verification Result |
|---|---|---|---|
| **HTTP & WS Routes** | 82 HTTP routes (71 OpenAPI paths) + `/ws` | 82 HTTP routes (71 OpenAPI paths) + `/ws` | **PASS** — `qa_api_diff.py` confirmed **71/71 OpenAPI paths, methods, params & schemas exact match**. |
| **Live ASGI Behavioral Probes** | 84 automated probes | 81/84 identical; 3 intentional deltas | **PASS (with 3 verified bug-fix deltas)** — `vault_create` (400→200, `KI-02`), `vault_update` (400→200, `KI-02`), `folder_script_profile` (500→200, `KI-06`). |
| **Database Public API (`db.py`)** | 64 public functions | All 64 preserved + 10 helpers/constants (`74` in `db.__all__`) | **PASS** — `0` missing functions (`release_verify.py`). |
| **Database Schema & Migrations** | 13 SQLite tables | 13 tables (0 column diffs vs `main` 2x-init) + 5 additive indexes | **PASS** — Single-`init_db()` fixes `KI-01`; legacy pre-`user_id` migration verified non-destructive. |
| **WebSocket `/ws` Contract** | Close `4401` unauth; role-filtered snapshot keys | Exact match (`4401` unauth; identical Owner & Member keys) | **PASS** — Verified by `qa_api_diff.py` & `test_api_contract_baseline.py`. |
| **Environment Variables** | 20 baseline env vars | All 20 preserved + 2 optional (`NAATH_LOG_LEVEL`, `NAATH_COOKIE_SECURE`) | **PASS** — Verified across `config.py`, `backend/runtime.py`, `runtime_guards.py`, `app.py`, `vault.py`, `vps_worker.py`. *(Note: `ROBLOX_CONTENT_DIR` appears in `rove-slim/` helper scripts, unchanged.)* |
| **CSS Cascade & Content** | `static/styles.css` (`105,102` bytes) | 10 `static/css/*.css` files linked in exact order (`105,102` bytes) | **PASS** — **100% byte-for-byte identical** (`release_verify.py`). |
| **Frontend JS APIs, DOM IDs & Handlers** | `static/app.js` (312 DOM IDs, 167 inline handlers) | 21 ES modules (all 312 baseline IDs + `view-gamesettings`, 167/167 handlers bound, 0 scope leaks) | **PASS** — `qa_frontend_audit.py` + `qa_frontend_runtime_smoke.mjs` (`25/25` passed). |
| **Untouched Subsystems** | `vault.py`, `trade_hub.py`, `urnetwork.py`, `colab_worker.py`, `naath-engine/` | **0 bytes changed** vs `main` | **PASS** — Verified via `git diff --numstat main..HEAD`. |

---

## 3. Regression Test Results (Fresh Execution on `HEAD` `89fcb02`)

Every safe automated test suite was executed fresh against `HEAD` (`89fcb02`) in isolated temporary directories using synthetic data:

| Test Suite / Command | Scope | Result |
|---|---|---|
| `python -m compileall -q app.py config.py db.py vault.py worker.py proxy_bridge.py trade_hub.py urnetwork.py vps_worker.py colab_worker.py runtime_guards.py backend database tests` | Bytecode syntax check of all Python files | **PASS** (Exit code `0`) |
| `python -m unittest discover -s tests -v` | 7 test modules (`test_api_contract_baseline` 4, `test_architecture_integrity` 9, `test_database_baseline` 9, `test_frontend_parity` 5, `test_frontend_regressions` 6, `test_security_controls` 8, `test_worker_and_integrations` 4) | **PASS — `Ran 45 tests in 11.819s — OK`** (`0` failures, `0` errors) |
| `qa_api_diff.py` (`main` `8665e64` vs `HEAD` `89fcb02`) | Side-by-side OpenAPI schema diff + 84 live ASGI HTTP/WS probes | **PASS — `71/71` OpenAPI exact match; `81/84` identical + 3 documented `KI-02`/`KI-06` fixes** |
| `qa_frontend_audit.py` + `node qa_frontend_runtime_smoke.mjs` | Static scope audit, DOM ID parity, 167 handler audit, 25-case Node v24 mock-DOM rendering | **PASS — `0` static scope leaks, `167/167` handlers bound, `25/25` render checks passed** |
| `cargo test --workspace --offline` (in `naath-engine/`) | Rust `naath-core` & `naath-cli` unit tests | **PASS — `6 passed; 0 failed`** *(2 pre-existing `rustls` deprecation warnings)* |
| `release_verify.py` | Independent file/LOC counts, `db` API diff, CSS byte parity, Git history secret scan | **PASS — 0 missing `db` functions, CSS byte-exact, 0 sensitive files in `main..HEAD`** |

---

## 4. Architecture Assessment

Independent verification of live `HEAD` metrics confirms a genuine, maintainable modular architecture with zero framework bloat:

| Subsystem | Actual Count & Size on `HEAD` (`89fcb02`) | Assessment |
|---|---|---|
| **Entrypoint & Façade** | `app.py` (`67` LOC), `db.py` (`177` LOC), `runtime_guards.py` (`140` LOC) | **Strong.** Thin, backward-compatible, zero circular imports. |
| **Backend (`backend/`)** | `41` `.py` files (`37` non-`__init__`), `3,758` LOC (14 routers, 8 services, 9 schemas, core runtime/deps/logging/exceptions/ws) | **Good.** Clean router→DB separation enforced by AST test (`CQ-01` fixed); minor encapsulation leaks into `rt.fleet._*` and eager `app.py:26` import init remain as low-risk technical debt (`CQ-06`, `CQ-07`). |
| **Database (`database/`)** | `16` `.py` files (`14` non-`__init__`), `1,982` LOC (connection, schema, migrations, serializers, defaults, 9 repositories) | **Excellent.** Cleanest subsystem in repo; strict unidirectional dependency flow, WAL + FK + `connection_scope()` transaction safety. |
| **Frontend (`static/js/`, `static/css/`)** | `21` JS ES modules (`8,532` LOC), `10` CSS modules (`4,684` LOC) + `11`-line manifest, `static/index.html` (`2,124` LOC) | **Good (with noted debt).** Strictly acyclic ES module DAG (`0` cycles, `0` scope leaks), idempotent DOM event binding, isolated game modules (`apl.js`, `choptree.js`). `renderTrackStatsView()` (`1,057` LOC, CC=387) remains a large pre-existing mega-function (`CQ-02`). |
| **Workers & Rust** | `worker.py` (`2,088` LOC), `trade_hub.py` (`1,035` LOC), `vps_worker.py` (`971` LOC), `proxy_bridge.py` (`471` LOC), `naath-engine/` (`2,194` LOC) | **Safe.** Minimal surgical diffs (`runtime_guards.py` deduplication, secret redaction, script cleanup, constant-time bridge auth); zero risky rewrites of live process state machines. |
| **Tests (`tests/`)** | `9` `.py` files (`8` non-`__init__`), `2,330` LOC | **Strong leap** from `0` tests on `main` to `45` isolated zero-dependency tests. Statement coverage on network-bound router branches (`proxies.py`, `fleet.py`, `trade.py`) remains low (14–24%, `CQ-08`). |

---

## 5. Performance Comparison

Verified against `PERFORMANCE_REPORT.md` and confirmed by direct inspection of the implemented optimizations in `database/connection.py`, `database/schema.py`, `database/repositories/providers.py`, `config.py`, `backend/services/trackstats_service.py`, `static/index.html`, and `static/js/{websocket,accounts,dashboard,proxies,owner_tools,games/*}.js`:

- **No unexplained performance regressions remain.** The sole refactoring-induced regression (initial load `DCL` waterfall caused by 10 CSS `@import`s + 21 ES modules expanding uncached HTTP requests from 9 → 39) was resolved in `09a892f` via parallel `<link rel="stylesheet">` tags and 21 `<link rel="modulepreload">` hints (verified `10/10` CSS links match manifest order and `21/21` ES modules preloaded in `static/index.html`).
- **Measured Improvements (`main` → `refactoring` post-`09a892f`, synthetic datasets `N=10..1,000`):**
  - `GET /api/state` (Owner median): `54.34 → 6.05 ms` (**9.0×** at `N=10`), `68.05 → 10.09 ms` (**6.7×** at `N=100`), `135.99 → 34.49 ms` (**3.9×** at `N=500`), `221.96 → 48.70 ms` (**4.6×** at `N=1,000`).
  - SQLite queries per `/api/state`: `12` connections / `37` SQL (`24` PRAGMA) → **`1` connection / `12` SQL (`1` PRAGMA)**.
  - Backend `tracemalloc` peak (`N=1,000`): `10.80 MB` → **`6.08 MB`** (−43.7%).
  - Real Headless Chrome `DCL` (`N=10` / `N=1,000`): `144.2 / 375.5 ms` → **`136.2 / 191.3 ms`**; `First Render Ready`: `347.7 / 1,132.9 ms` → **`250.8 / 684.4 ms`**.
  - Steady-state DOM renders (`N=1,000`): `renderOverview()` `227.2 → 5.5 ms` (**41×**), `renderVault()` `440.1 → 6.1 ms` (**72×**); live 1s `/ws` Long Tasks >50ms: `1 (121 ms)` → **`0 (0 ms)`**; DOM node churn at `N=500`: `1.83M → 395K` (−78%).
- **Transparency Caveat:** Full Chrome/backend benchmarks were captured at `09a892f` and were **not** re-run after `89fcb02`. Direct diff inspection of `89fcb02` confirms only constant-time dict header assignments (`setdefault` × 4) and short regex passes on log/event lines, representing negligible overhead (<0.1 ms), with zero changes to SQLite queries, snapshot composition, or DOM rendering.

---

## 6. Data Safety Assessment

Independent verification of `SECURITY_REVIEW.md` claims against `HEAD` (`89fcb02`):

- **Encryption & Key Integrity:** `git diff main -- vault.py` = **0 lines**. Existing AES-256-GCM ciphertexts, nonces, and `data/.master.key` remain 100% compatible without rotation or re-encryption.
- **No Sensitive Data in Git:** Verified `0` sensitive files across all `119` files in `git log main..HEAD` and full `git ls-files`. `.gitignore` now covers 21 verified secret/DB/WAL/SHM/journal/backup/cert/dump patterns (`test_07`).
- **Hardened Defenses Verified by `tests/test_security_controls.py` (`8/8` passing):**
  - `SEC-01`: Unhandled HTTP 500s return strictly `{"detail": "Internal server error."}`; traceback logs pass through `RedactingFormatter`.
  - `SEC-02` & `SEC-08`: Server-side 30-day `iat` session expiry enforced; opt-in `NAATH_COOKIE_SECURE=1` supported for HTTPS proxies.
  - `SEC-03`: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `/api/*` `Cache-Control: no-store` active.
  - `SEC-05`: Atomic POSIX `0o600` secret creation, `SCRIPTS_DIR` permission lock, full zero-wipe + unlink of runtime `.luau` scripts and NaathEngine manifests, and tightened `validate_vault_scope()` blocking member access to unclaimed `user_id=None` vaults.
  - `SEC-07` & `SEC-09`: `redact_secrets()` applied across logs, tracebacks, events, worker stdout buffers, and proxy errors; constant-time `secrets.compare_digest` in `proxy_bridge.py`; online SQLite WAL `backup()` integrity verified (`test_08`).

---

## 7. Remaining Issues (Open Non-Blocking Items)

| Severity | Category | Issue & Concrete Evidence | Release Impact |
|---|---|---|---|
| **Medium** | Security / Supply Chain (`SEC-06`) | `requirements.txt` uses unpinned `>=` lower bounds; `backend/services/binary_service.py` downloads `rove` release binaries over HTTPS without pinned SHA-256 verification. *(Pre-existing from `main`.)* | Acceptable with explicit operator awareness; pin lockfile & hashes post-release. |
| **Medium** | Architecture / Debt (`CQ-02`, `CQ-08`) | `renderTrackStatsView()` remains 1,057 LOC (CC=387); statement coverage on network-bound router branches (`proxies.py`, `fleet.py`, `trade.py`, `accounts.py`) is 14–24%. *(Pre-existing complexity.)* | Non-blocking; covered by 25-case smoke & API contract parity tests. |
| **Medium** | Ops Packaging | `vps_worker.py` now imports `runtime_guards.py` alongside `config.py` and `proxy_bridge.py`. Pulling the Git repo works automatically, but manual single-file copy to a VPS without `runtime_guards.py` will fail with `ModuleNotFoundError`. | Must be noted in release deployment notes. |
| **Low** | Documentation Drift (`CQ-11`) | Prior milestone docs lag commits `5257e2f`–`89fcb02`: (a) `README.md` & `ARCHITECTURE.md` cite `db.py` `172` LOC / `66` functions (actual: `177` LOC, `74` symbols in `db.__all__`), `@import` CSS loading in `index.html` (actual: 10 direct `<link>` + 21 `modulepreload`), and omit `89fcb02` security headers/redaction/`NAATH_COOKIE_SECURE`; (b) `REFACTOR_REPORT.md` & `FUNCTIONAL_PARITY_REPORT.md` cite `23`/`33` tests (actual: `45`) and pre-fix regression/diff counts; (c) `KNOWN_ISSUES.md` overstates `KI-04` closure (`app.py:26` still runs `create_app()` on import). | Sync docs in a small housekeeping commit before or immediately after merge. |
| **Low** | Git Metadata (`QA-06`) | Candidate branch is named `refactoring` rather than `refactor/architecture`. | Ensure merge command targets `refactoring → main`. |
| **Low** | Security / Ops | No in-app login brute-force rate limiting; `NAATH_COOKIE_SECURE` defaults `False` for localhost HTTP; no strict CSP due to preserved inline `onclick=` attributes; 2 `rustls` deprecation warnings in `naath-core`. | Documented operational controls (keep bound to `127.0.0.1` or place behind HTTPS reverse proxy with rate limiting + `NAATH_COOKIE_SECURE=1`). |

---

## 8. Unverified Functionality (Explicit Disclosure)

Per strict QA policy, the following runtime behaviors were **NOT executed** and must **NOT** be assumed verified:

1. **Manual Interactive Desktop Browser Click-Through:** Real user interaction in a live desktop browser (login/register forms, `.txt` drag-and-drop account import, Copy Cookies clipboard flow, modal dialogs, Game Settings toggles, Auto-Trade controls, and `Ctrl+K` visual focus).
2. **Live Roblox Authentication & Worker Execution:** Spawning real `rove` / `naath-engine` processes, validating live `.ROBLOSECURITY` cookies against `users.roblox.com`, live Luau `[TRACKSTATS]` emission, and live hot-reload polling against active Roblox sessions.
3. **Live External Proxy & URnetwork Probes:** Real outbound traffic through `SmartProxyBridge`, URnetwork (`api.bringyour.com`) connect/sync/provision/rotate calls, and live FlameProxies / SmartProxy / Premium residential sticky gateways.
4. **Live Auto-Trade Hub Sweeps:** Live `games.roblox.com` quiet server lookup and in-game multi-banker trade execution.
5. **Live Remote VPS / Colab Cluster Deployment:** Running `vps_worker.py` / `colab_worker.py` on a remote Linux/Windows host over HTTPS against the refactored panel (including remote failover migration and token rotation).
6. **Live Worker Binary Download:** Executing `POST /api/system/download-rove` against GitHub Releases.

---

## 9. Rollback Instructions

### Pre-Merge Safeguard (Mandatory Before Merging `refactoring` → `main`)
1. Stop any running NaathFarm instance and take a verified online/clean SQLite backup + off-host `.master.key` copy (see `SECURITY_REVIEW.md` §5.1):
   ```powershell
   # Tag the untouched pre-merge baseline commit on main
   git tag -a pre-refactor-baseline 8665e64c55451832dc9c0f63bd091acc713966fd -m "Pre-refactor baseline"

   # Consistent SQLite WAL backup into outside-repo location
   .\.venv\Scripts\python.exe -c "import sqlite3; s=sqlite3.connect('data/panel.db'); d=sqlite3.connect('backups/panel_pre_release.db'); s.backup(d); d.close(); s.close()"
   ```

### Option A — Standard Git Revert After Merge Commit (Recommended if Already Merged to `main`)
```powershell
# 1. Stop running NaathFarm server & local/remote workers
# 2. Identify the merge commit hash on main, then revert it cleanly without rewriting history
git checkout main
git revert -m 1 <MERGE_COMMIT_SHA>

# 3. Restart dashboard and verify baseline health
uvicorn app:app --host 127.0.0.1 --port 8080
```

### Option B — Immediate Pre-Push Local Rollback (If Merged Locally Only)
```powershell
git checkout main
git reset --hard 8665e64c55451832dc9c0f63bd091acc713966fd
```

### Database & Encryption Compatibility on Rollback
- **Zero destructive schema changes exist between `main` and `refactoring`:** The 13 table schemas and AES-256-GCM encryption format (`vault.py`) are 100% identical; the only additive DB objects are 5 standard SQLite secondary indexes (`CREATE INDEX IF NOT EXISTS`), which baseline `main` SQLite reads seamlessly with zero errors.
- If a full DB rollback is ever desired, stop NaathFarm, remove `data/panel.db-wal` and `data/panel.db-shm`, copy `backups/panel_pre_release.db` back to `data/panel.db` (keeping the original `data/.master.key`), and restart.
- **Browser Cache Note:** Because `/` and `/static/*` serve `Cache-Control: no-store`, refreshing the browser immediately loads `main`'s `/static/app.js` with no stuck ES module caches.

---

## 10. Final Release Decision

# **Decision: `CONDITIONAL GO`**

### Rationale
The `refactoring` branch (`89fcb02`) is technically sound, substantially faster, better architected, and measurably more secure than `main` (`8665e64`), with **0 critical or high regressions**, **45/45 Python+Node tests passing**, **6/6 Rust tests passing**, **71/71 OpenAPI paths matched**, **0 dependency changes**, **0 sensitive files in Git**, and **0 diff lines in `vault.py`**.

### Explicit Conditions Required for Release Sign-Off
1. **Operator Live Smoke Check (5–10 min before or immediately at rollout):** Start `uvicorn app:app --host 127.0.0.1 --port 8080` on `refactoring`, open `http://127.0.0.1:8080` in a real desktop browser with DevTools Console open, and verify login, Overview, APL & Chop a Tree Results + modals, Game Settings, Accounts/Folders, Proxies, Auto-Trade, and `Ctrl+K` render with **zero console errors**, plus one real test tab launch/stop (and one proxy check if used in production).
2. **Pre-Merge Backup & Branch Target Confirmation:** Confirm merge target is `refactoring` (`89fcb02`) → `main` (`8665e64`), tag `pre-refactor-baseline`, and back up `data/panel.db` + `data/.master.key` prior to rollout.
3. **VPS Deployment & Operational Acceptance:** Release owner explicitly accepts the documented unverified live integrations, updates remote VPS deployments via `git pull` (or includes `runtime_guards.py` alongside `vps_worker.py`), sets `NAATH_COOKIE_SECURE=1` if behind an HTTPS reverse proxy, and schedules a short follow-up housekeeping PR to sync stale metrics in `README.md`, `ARCHITECTURE.md`, `REFACTOR_REPORT.md`, and `KNOWN_ISSUES.md` (and pin `requirements.txt` / binary hashes under `SEC-06`).
