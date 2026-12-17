# NaathFarm — Incremental Architecture Refactoring Plan

## 1. Baseline & Git State
- **Repository:** `C:\Users\fajar\vibecoding\NaathFarm`
- **Original Functional Baseline (`main`):** `8665e64c55451832dc9c0f63bd091acc713966fd` (`main` is strictly unmodified and serves as the source of truth)
- **Active Refactoring Branch:** `refactoring` (branched cleanly from `main` at `8665e64`; note: created locally/remotely per user request immediately prior to refactoring; no pushes or merges will be performed during this refactor)
- **Preserved Stack:** Python 3.14, FastAPI `0.168.1`, Uvicorn `0.57.0`, Pydantic v2, Cryptography (AES-256-GCM), psutil, SQLite (WAL mode), Vanilla JavaScript (Native ES Modules), HTML/CSS, existing Rust workspace (`naath-engine/`).

---

## 2. Baseline Repository Audit

### 2.1 File Size & Coupling Inventory (Before)
| File | Lines | Primary Responsibilities (Monolith Debt) |
|---|---:|---|
| `static/app.js` | 8,099 | 260 top-level functions, global state, auth, API/WS client, APL TrackStats, Chop a Tree TrackStats, Game Settings PRO, Owner Script Studio, Accounts/Folders, Proxies, Auto-Trade, Modals |
| `static/styles.css` | 4,684 | Base tokens, layout shell, components, RPG Game Windows, Universal Results, Game Settings, Modals, Auto-Trade, Responsive rules in one stylesheet |
| `static/index.html` | 2,094 | Multi-view SPA shell with 162 inline `on*` event handler bindings |
| `app.py` | 2,854 | 83 FastAPI routes (82 HTTP + 1 WebSocket `/ws`), 25+ Pydantic schemas, auth/RBAC helpers, 400-line `build_state_snapshot`, proxy/URnetwork/trade/hot-reload/system endpoints |
| `worker.py` | 2,147 | Process orchestrator, proxy resolver, remote cluster coordinator, Luau bridge wrapper, resource watchdog |
| `db.py` | 1,696 | Connection helper, 13-table DDL, non-destructive migrations, defaults, serializers, and 66 repository functions across 9 domains |
| `trade_hub.py` | 1,035 | Multi-banker Auto-Trade orchestrator and Luau generator |
| `vps_worker.py` | 1,010 | Remote VPS worker agent with localhost relay and RAM/CPU watchdog |
| `proxy_bridge.py` | 471 | Async local HTTP-CONNECT/SOCKS5h bridge and proxy health tester |
| `colab_worker.py` | 285 | Standalone cloud worker script |
| `urnetwork.py` | 265 | URnetwork API client |
| `config.py` | 160 | Paths, ACLs, binary auto-detection |
| `vault.py` | 73 | AES-256-GCM encryption and cookie file materialization |

### 2.2 Baseline API Surface (83 Routes)
- **Pages & State (2):** `GET /`, `GET /api/state`
- **Auth & Owner Access (8):** `GET /api/auth/me`, `POST /api/auth/setup-owner`, `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `POST /api/auth/redeem`, `POST /api/auth/owner-login`, `POST /api/auth/owner-logout`
- **Admin Users & Keys (5):** `GET /api/admin/users`, `PATCH /api/admin/users/{target_uid}`, `GET /api/admin/keys`, `POST /api/admin/keys`, `DELETE /api/admin/keys/{key_id}`
- **Game Catalog (5):** `GET /api/admin/games`, `POST /api/games`, `PUT /api/games/{game_id}`, `PATCH /api/games/{game_id}/toggle`, `DELETE /api/games/{game_id}`
- **Folders / Vaults (3):** `POST /api/vaults`, `PUT /api/vaults/{vault_id}`, `DELETE /api/vaults/{vault_id}`
- **Accounts (9):** `POST /api/accounts`, `POST /api/accounts/bulk`, `POST /api/accounts/export-cookies`, `PATCH /api/accounts/{account_id}`, `POST /api/accounts/check`, `DELETE /api/accounts/issues`, `DELETE /api/accounts/{account_id}`, `POST /api/accounts/{account_id}/stop`, `POST /api/accounts/{account_id}/restart`, `GET /api/accounts/{account_id}/logs` *(10 routes)*
- **Scripts & Profiles (7):** `POST /api/scripts`, `PUT /api/scripts/{script_id}`, `DELETE /api/scripts/{script_id}`, `PUT /api/admin/folder-script`, `POST /api/profiles`, `PUT /api/profiles/{profile_id}`, `DELETE /api/profiles/{profile_id}`
- **Proxies, URnetwork & Smart/Premium Gateways (20):** `/api/proxies/*` (7), `/api/urnetwork/*` (4), `/api/premium-proxy/*` (5), `/api/smart-proxy/*` (4)
- **Game Settings (3):** `GET /api/game-settings`, `PUT /api/game-settings`, `POST /api/game-settings/reset`
- **Fleet & Remote Cluster / Hot-Reload (12):** `/api/fleet/*` (4), `/api/remote/*` (6), `/api/internal/hot/*` (2)
- **Auto-Trade (5):** `GET /api/trade/status`, `GET /api/trade/quiet-server`, `GET /api/trade/resolve-banker`, `POST /api/trade/start`, `POST /api/trade/stop`
- **System (2):** `POST /api/system/bench-naath`, `POST /api/system/download-rove`
- **WebSocket (1):** `WEBSOCKET /ws`

### 2.3 Database Schema (13 SQLite Tables)
`accounts`, `scripts`, `profiles`, `telemetry`, `game_settings`, `proxies`, `games`, `vaults`, `provider_configs`, `users`, `license_keys`, `user_game_settings`, `vault_game_settings`.

---

## 3. Target Modular Architecture

### Phase 1 — Frontend (`static/js/` ES Modules + `static/css/` Modules)
- `static/styles.css` becomes a clean manifest importing 9 ordered CSS modules under `static/css/`:
  1. `tokens-base.css` (variables, reset, buttons, forms, tables, modals, toast)
  2. `gamesettings.css` (Linear-style dark Game Settings + Owner Script Studio)
  3. `results-apl.css` (TrackStats KPIs, RPG Game Windows, sprite cards, tier strip, breakdown modal)
  4. `shell.css` (Obsidian + Emerald/Cyan sidebar, topbar, auth overlay, folder grid)
  5. `proxies.css` (SmartProxy & country load grid)
  6. `accounts-scripts.css` (Color swatches, upgraded Accounts view, IDE Scripts workspace, Issue badges)
  7. `trade.css` (Auto-Trade hub & multi-banker lanes)
  8. `results-universal.css` (Universal & Chop a Tree Results panel + Playtime Coins)
  9. `modals-import.css` (Import `.txt` dropzone, Copy Cookies modal, responsive overrides)
- `static/js/` native ES Modules loaded from `static/index.html` via `<script type="module" src="/static/js/main.js">`:
  - `state.js` — centralized reactive store (`store`), caches, tier filter persistence
  - `api.js` — `api()` HTTP wrapper + `showToast()` + clipboard utilities
  - `format.js` — `escHtml`, `fmtNum`, `fmtCompact`, `fmtUptime`, `fmtBytes`, `fmtExpiry`, metric parsers
  - `components.js` — shared UI helpers (`setTxt`, `patchHtmlKeepScroll`, `renderAccStatusBadge`, `getIssueMeta`, color swatches, folder SVGs)
  - `navigation.js` — `switchMainView`, breadcrumbs, sidebar jump, `switchResultsSub`, `jumpToVault`, `selectGameTrack`
  - `auth.js` — authentication overlay, login/register/owner setup, `renderOwnerUi`, admin users & keys, game catalog admin
  - `games/apl.js` — Anime Pixel Legends sprites, rarity colors, emblems, APL TrackStats aggregation & RPG Game Windows renderer
  - `games/choptree.js` — Chop a Tree and Grow an Egg Playtime Coins (`P`), universal holdings extraction & multi-game panel renderer
  - `trackstats.js` — Results orchestrator (switcher, dynamic table schema, filters, Average Breakdown / Equipped Usage / Inventory modals)
  - `dashboard.js` — Topbar, Overview/Home view, Performance sub-tab, Event feed
  - `accounts.js` — Folders/Vaults modals, Bulk Import / `.txt` dropzone, Copy Cookies modal, Accounts list, Bulk actions, Cookie checker
  - `proxies.js` — SmartProxy, Premium Gateway, URnetwork, Custom Proxy pool management
  - `trade.js` — Multi-game Auto-Trade hub & multi-banker lane controls
  - `settings.js` — Game Settings PRO schema, presets (`No Preset / Script` .. `Balanced`), per-folder scoping, Owner Script Studio
  - `owner_tools.js` — Scripts workspace, Launch Profiles workspace, Console log modal, VPS Cluster modal
  - `websocket.js` — Live WebSocket client (`connectWS`, `refreshOnce`, `renderAll`)
  - `bindings.js` — Explicit `window.*` registration for all inline HTML/template event handlers (eliminating arbitrary globals while preserving 100% HTML compatibility)
  - `main.js` — Application bootstrap and deduplicated DOM event wiring

### Phase 2 — Backend (`backend/` Modular FastAPI Package + Lightweight `app.py`)
- `backend/logging_config.py` — Standardized logger setup
- `backend/runtime.py` — Shared application runtime container (`vault`, `fleet`, `trade_hub`, `ws_clients`, auth secrets/tokens)
- `backend/exceptions.py` — Standardized exception handlers
- `backend/dependencies.py` — Cookie/HMAC session helpers, `require_user`, `require_owner`, `check_vault_access`, `check_account_access`, `validate_vault_scope`, `verify_local_hot_auth`, `verify_ingest_token`
- `backend/websocket.py` — WebSocket `/ws` handler and state broadcast loop
- `backend/schemas/` — Domain Pydantic models (`auth.py`, `accounts.py`, `games.py`, `scripts.py`, `proxies.py`, `fleet.py`, `trade.py`, `remote.py`)
- `backend/services/` — Business logic extracted from route handlers (`auth_service.py`, `account_service.py`, `trackstats_service.py`, `state_service.py`, `proxy_service.py`, `hot_reload_service.py`, `binary_service.py`)
- `backend/routers/` — FastAPI `APIRouter` modules preserving all 83 exact URLs & HTTP methods (`pages.py`, `auth.py`, `admin.py`, `games.py`, `vaults.py`, `accounts.py`, `scripts.py`, `profiles.py`, `proxies.py`, `game_settings.py`, `fleet.py`, `trade.py`, `remote.py`, `system.py`)
- `app.py` — Thin entrypoint (~120 lines) assembling FastAPI app, lifespan, static mount, routers, and backward-compatible re-exports (`app`, `build_state_snapshot`, `fleet`, `vault`, `trade_hub`, `INGEST_TOKEN`).

### Phase 3 — Database (`database/` Package + Backward-Compatible `db.py` Façade)
- `database/connection.py` — SQLite WAL connection context manager, explicit transaction helper, dynamic `DB_PATH` syncing for isolated test DBs
- `database/defaults.py` — `STARTER_TRACKSTATS_SCRIPT`, `DEFAULT_GAME_SETTINGS`, `_SAFE_KEEP_FEATURES`
- `database/schema.py` — Idempotent DDL for all 13 tables
- `database/migrations.py` — Non-destructive column/index migrations & default seeding
- `database/serializers.py` — Shared JSON/row deserializers (accounts, vaults, profiles, game settings, users)
- `database/repositories/` — Domain repositories (`users.py`, `accounts.py`, `games.py`, `vaults.py`, `scripts.py`, `profiles.py`, `proxies.py`, `settings.py`, `providers.py`)
- `db.py` — Thin backward-compatible façade exporting all 66 original public functions & constants.

### Phase 4–6 — Modularity, Cleanup, Verification & Final Documentation
- Isolate game-specific logic, remove dead code/unused imports, standardize logging and type annotations, verify zero circular imports, run full regression suite (`tests/`), and deliver `ARCHITECTURE.md`, updated `README.md`, `KNOWN_ISSUES.md`, `REFACTOR_PROGRESS.md`, and `REFACTOR_REPORT.md`.
