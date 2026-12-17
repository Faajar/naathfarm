# NaathFarm — System Architecture

> Applies to branch `refactoring` (refactored from `main` baseline `8665e64`).

## 1. High-Level Architecture

NaathFarm retains its zero-build, lightweight technology stack (**Python + FastAPI + Vanilla JS Native ES Modules + Modular CSS + SQLite + Rust `naath-engine`**) organized into strictly acyclic layers:

```mermaid
flowchart TD
    Browser["Browser UI (static/index.html)"]
    ESModules["Frontend ES Modules (static/js/ — 21 modules)"]
    CSSModules["Modular CSS (static/css/ — 10 ordered modules)"]

    Entry["app.py (67-line entrypoint)"]
    Factory["backend/app_factory.py"]
    Routers["backend/routers/* (14 APIRouters) + backend/websocket.py"]
    Deps["backend/dependencies.py (Auth, RBAC, Ownership, Ingest Guards)"]
    Services["backend/services/* (8 Domain Services)"]
    Runtime["backend/runtime.py (AppRuntime Singleton)"]

    DBFacade["db.py (Backward-Compatible Façade)"]
    DBRepos["database/repositories/* (9 Domain Repositories)"]
    DBCore["database/{connection,schema,migrations,serializers,defaults}.py"]
    SQLite[("SQLite WAL (data/panel.db)")]

    Workers["worker.py / trade_hub.py / vps_worker.py / proxy_bridge.py"]
    Guards["runtime_guards.py (Watchdog, Backoff, Issue Classifier)"]
    Vault["vault.py (AES-256-GCM CookieVault)"]
    Rust["naath-engine/ (Rust Workspace)"]

    Browser --> ESModules
    Browser --> CSSModules
    ESModules -- "HTTP JSON + /ws" --> Entry
    Entry --> Factory --> Routers
    Routers --> Deps
    Routers --> Services
    Services --> Runtime
    Services --> DBFacade
    Services --> Guards
    Runtime --> Workers
    Runtime --> Vault
    Workers --> Guards
    Workers --> DBFacade
    Workers --> Vault
    Workers -.-> Rust
    DBFacade --> DBRepos --> DBCore --> SQLite
```

---

## 2. Backend Layer (`app.py` + `backend/`)

| Layer | Responsibility | Key Files |
|---|---|---|
| **Entrypoint** | Minimal ASGI bootstrap (`uvicorn app:app`) + backward-compatible symbol exports | `app.py` (67 lines) |
| **App Factory & Runtime** | FastAPI lifespan, no-cache static middleware, exception handler wiring, lazy-safe runtime singleton | `backend/app_factory.py`, `backend/runtime.py`, `backend/exceptions.py`, `backend/logging_config.py` |
| **Dependencies & Security** | HMAC session cookies, Owner Key auth, RBAC (`require_owner`, `require_user`), vault/account ownership checks, `X-Ingest-Token` & localhost guards | `backend/dependencies.py` |
| **Schemas** | Strictly domain-scoped Pydantic v2 request validation models | `backend/schemas/{auth,accounts,games,vaults,scripts,proxies,fleet,trade,remote}.py` |
| **Routers** | Thin HTTP handlers delegating business logic to services (82 HTTP routes + `/ws` = 83 routes) | `backend/routers/{pages,auth,admin,games,vaults,accounts,scripts,profiles,proxies,game_settings,fleet,trade,remote,system}.py`, `backend/websocket.py` |
| **Services** | Testable business logic decoupled from HTTP transport | `backend/services/{auth_service,account_service,trackstats_service,state_service,proxy_service,hot_reload_service,remote_service,binary_service}.py` |

### Key Cross-Cutting Flows

1. **Authentication & RBAC Isolation:**
   - Passwords hashed with PBKDF2-HMAC-SHA256 (200,000 iterations).
   - Sessions signed with HMAC-SHA256 HTTP-only cookie (`nf_session`).
   - Workspace Owner privileges unlock Game Catalog, Scripts IDE, Launch Profiles, User/License Key admin, Smart/Premium proxy gateway config, host metrics, and VPS cluster endpoints.
   - Regular members (`role="member"`, Gmail-validated registration) receive role-filtered state snapshots (`host=None`, `scripts=[]`, `vault.script_id` stripped, no `ram_mb`/`cpu_pct`, and accounts/vaults strictly scoped to `user_id`).

2. **Live Hot-Reload Pipeline (Local & Remote VPS):**
   - `backend/services/hot_reload_service.py` computes script (`sv`) and Game Settings (`gv`) hashes for both `/api/internal/hot/*` (localhost-restricted) and `/api/remote/hot/*` (token-authenticated).
   - Folder-level Owner script override (`vaults.script_id`) takes precedence over profile script; `script_id=0` or `"No Script (AFK Only)"` serves `noscript_0` and the clean AFK stub without requiring tab restarts.

3. **Shared Worker Guards (`runtime_guards.py`):**
   - Zero-dependency module shared by `worker.py`, `vps_worker.py`, and `backend/services/state_service.py`.
   - Centralizes `classify_issue_reason()`, `is_fatal_account_error()`, `is_fatal_marker()`, OOM exit-code penalties, exponential reconnect backoff, and RAM/CPU watchdog thresholds.

---

## 3. Database Layer (`db.py` + `database/`)

- **`database/connection.py`**: WAL-mode SQLite connection context manager with foreign keys enabled, automatic commit/rollback on error, guaranteed `conn.close()`, and dynamic path override (`set_db_path()`) for isolated testing.
- **`database/schema.py`**: Canonical idempotent DDL for all 13 tables (`accounts`, `scripts`, `profiles`, `telemetry`, `game_settings`, `proxies`, `games`, `vaults`, `provider_configs`, `users`, `license_keys`, `user_game_settings`, `vault_game_settings`).
- **`database/migrations.py`**: Non-destructive `ALTER TABLE` upgrades, safe legacy `vaults` rebuild preserving `script_id`, and idempotent initial seeding (`init_db()`).
- **`database/serializers.py`**: Consistent SQLite Row-to-dict normalization and `DEFAULT_GAME_SETTINGS` deep-merging.
- **`database/repositories/`**: 9 focused repositories (`accounts`, `games`, `vaults`, `scripts`, `profiles`, `settings`, `proxies`, `providers`, `users`).
- **`db.py`**: Thin 172-line façade re-exporting all 66 baseline public functions and constants for full backward compatibility with `worker.py`, `trade_hub.py`, and external scripts.

---

## 4. Frontend Layer (`static/index.html`, `static/css/`, `static/js/`)

### Strictly Acyclic ES Module Layers (`static/js/`)

```mermaid
flowchart BT
    L0["Layer 0: state.js (store + hooks), format.js, api.js, settings_schema.js"]
    L1["Layer 1: components.js"]
    L2["Layer 2: games/apl.js, games/choptree.js"]
    L3["Layer 3: navigation.js, auth.js, dashboard.js, trackstats_modals.js, trackstats.js, accounts.js, settings.js, proxies.js, trade.js, owner_tools.js"]
    L4["Layer 4: websocket.js, events.js"]
    L5["Layer 5: bindings.js (167 explicit window handlers)"]
    L6["Layer 6: main.js (bootstrapApp)"]

    L6 --> L5 --> L4 --> L3 --> L2 --> L1 --> L0
```

- **Zero circular imports** (enforced automatically by `tests/test_frontend_parity.py`).
- **Centralized state (`store`)** replaces 59 loose globals; cross-feature callbacks route through the `hooks` registry wired once in `main.js`.
- **Idempotent DOM listeners (`events.js`)** prevent duplicate bindings.
- **Explicit `window` exposure (`bindings.js`)** preserves 100% compatibility with existing `static/index.html` and template `on*=` attributes without polluting global scope with internal state.
- **Modular CSS (`static/styles.css` → `static/css/*.css`)**: 10 domain stylesheets imported in exact baseline cascade order (`base.css` → `modals-and-lanes.css`) preserving visual design pixel-for-pixel.
