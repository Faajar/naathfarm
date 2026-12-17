---
description: Permanent engineering, architecture, security, testing, and Git guidelines for the NaathFarm repository.
---

# NaathFarm — Engineering Guidelines (`AGENTS.md`)

Permanent engineering standards for all human and AI contributors working on **NaathFarm**. Every rule reflects the actual modular architecture and automated guardrails in this repository.

---

## 1. Core Engineering Principles (Non-Negotiable)

1. **Reuse existing modules before creating new ones.** Check `backend/services/`, `database/repositories/`, `runtime_guards.py`, and `static/js/{format,components,api,state}.js` before adding files or helpers.
2. **Keep feature-specific logic isolated.** Game-specific TrackStats belong under `static/js/games/` (`apl.js`, `choptree.js`), schemas in `backend/schemas/` & `static/js/settings_schema.js`, and domain queries in `database/repositories/`.
3. **Avoid unnecessary global state.** Use `backend/runtime.py` (`AppRuntime`) on the backend and `store` / `hooks` in `static/js/state.js` on the frontend. Do not add loose `window.*` state or module globals.
4. **Avoid duplicated business logic.** Extract shared guards, formatters, and calculations into existing shared modules (`backend/dependencies.py`, `runtime_guards.py`, `backend/services/`, `static/js/components.js`).
5. **Avoid rebuilding existing functionality.** Extend proven abstractions (`connection_scope`, `patchHtmlKeepScroll`, `redact_secrets`, `enforce_member_tab_quota`) rather than introducing parallel utilities.
6. **Do not introduce dependencies without justification.** Preserve the zero-build stack (**Python + FastAPI + Uvicorn + Pydantic v2 + Cryptography + psutil + SQLite + Vanilla JS Native ES Modules + CSS + Rust `naath-engine`**). Never introduce React, Vue, TypeScript, bundlers, ORMs, or new pip/Cargo packages without explicit approval.
7. **Preserve backward compatibility.** Keep existing HTTP routes, WebSocket contracts, SQLite tables/data, `db.py` façade exports, `app.py` entrypoint bindings, and `vault.py` AES-256-GCM encryption format compatible.
8. **Add regression tests for confirmed bug fixes.** Write a failing test reproducing the issue in `tests/` before or alongside the minimal fix.
9. **Run relevant tests before declaring work complete.** Verify syntax, imports, and automated tests in isolated temporary environments.
10. **Never claim successful verification without evidence.** Report exact commands executed, counts, and exit codes. Explicitly disclose anything not executed (e.g., live Roblox sessions or manual desktop browser runs).
11. **Keep documentation synchronized with implementation.** Update `README.md`, `ARCHITECTURE.md`, `KNOWN_ISSUES.md`, and this file when changing modules, routes, env vars, schemas, or test suites.

---

## 2. Project Architecture Overview

NaathFarm is a single-node + remote-worker Roblox fleet dashboard built on strictly acyclic layers:

- **Web UI (`static/`):** `static/index.html` loads 10 ordered CSS modules (`static/css/*.css`) and 21 native ES modules (`static/js/*.js` via `main.js`) with `<link rel="modulepreload">` hints. Communicates via JSON REST (`/api/*`) and 1-second live snapshots (`/ws`).
- **FastAPI Backend (`app.py` + `backend/`):** Lightweight `app.py` delegates to `backend.app_factory.create_app()`, assembling security/cache middleware, sanitized exception handlers, static files, 14 `APIRouter` modules (82 HTTP routes), and `/ws`.
- **Persistence (`db.py` + `database/`):** SQLite in WAL mode with `PRAGMA foreign_keys=ON`, re-entrant `connection_scope()`, non-destructive migrations, 9 domain repositories, and a thin backward-compatible `db.py` façade.
- **Workers & Integrations (root `*.py` + `naath-engine/`):** Local `FleetManager` (`worker.py`), remote `vps_worker.py` / `colab_worker.py`, `trade_hub.py`, `proxy_bridge.py`, `urnetwork.py`, shared `runtime_guards.py`, AES-256-GCM `vault.py`, and the Pure-Rust `naath-engine/` workspace.

---

## 3. Directory Responsibilities

| Path | Responsibility |
|---|---|
| `app.py` | Lightweight ASGI entrypoint (`< 120` LOC) + backward-compatible exports (`app`, `vault`, `fleet`, `trade_hub`, `INGEST_TOKEN`, etc.). No route definitions or business logic. |
| `backend/app_factory.py` | FastAPI app construction, lifespan hooks, defensive security headers, static/API `Cache-Control`, router registration. |
| `backend/runtime.py` | `AppRuntime` singleton managing `vault`, `fleet`, `trade_hub`, and private secret files (`.ingest.token`, `.owner.key`, `.session.secret`). |
| `backend/dependencies.py` | Auth/RBAC guards (`require_user`, `require_owner`, `check_account_access`, `check_vault_access`, `validate_vault_scope`, `enforce_member_tab_quota`, `verify_ingest_token`, `verify_internal_hot_auth`). |
| `backend/exceptions.py` | Centralized unhandled HTTP 500 fallback returning sanitized JSON while logging server-side tracebacks. |
| `backend/logging_config.py` | `naathfarm.*` logger configuration, `redact_secrets()`, `SecretRedactionFilter`, and `RedactingFormatter`. |
| `backend/websocket.py` | `/ws` authenticated snapshot stream (`4401` unauth, `4403` banned). |
| `backend/routers/` | 14 domain `APIRouter` modules (`accounts`, `admin`, `auth`, `fleet`, `game_settings`, `games`, `pages`, `profiles`, `proxies`, `remote`, `scripts`, `system`, `trade`, `vaults`). Thin HTTP transport layer only. |
| `backend/schemas/` | 9 Pydantic v2 request validation modules. |
| `backend/services/` | 8 domain business-logic services (`account_service`, `auth_service`, `binary_service`, `hot_reload_service`, `proxy_service`, `remote_service`, `state_service`, `trackstats_service`). |
| `db.py` | Thin backward-compatible façade (`< 220` LOC) re-exporting all public repository functions and constants via `__all__`. |
| `database/` | `connection.py` (WAL + `connection_scope()`), `schema.py` (13 tables + indexes), `migrations.py` (non-destructive upgrades + seeds), `serializers.py`, `defaults.py`, and 9 `repositories/*.py`. |
| `runtime_guards.py` | Zero-dependency shared watchdog thresholds, fatal error markers, issue classifier (`classify_issue_reason`), and OOM backoff shared by `worker.py`, `vps_worker.py`, and `backend/services/state_service.py`. |
| `config.py` & `vault.py` | Filesystem paths, OS ACL locking, TTL-cached binary discovery (`config.py`), and AES-256-GCM encryption/temp-file wipe (`vault.py`). |
| `worker.py`, `vps_worker.py`, `trade_hub.py`, `proxy_bridge.py`, `urnetwork.py`, `colab_worker.py` | Worker process orchestration, remote VPS agent, multi-banker Auto-Trade hub, async local proxy bridge, and URnetwork client. |
| `static/css/` & `static/styles.css` | 10 cascade-ordered domain CSS modules + compatibility manifest (`styles.css`). |
| `static/js/` | 21 native ES modules across 7 acyclic layers, including `games/apl.js` and `games/choptree.js`. |
| `tests/` | Isolated zero-dependency unit, API contract, DB, frontend parity/regression, worker, and security suites using `tests/asgi_client.py`. |
| `naath-engine/` | Pure-Rust multi-session workspace (`naath-core`, `naath-cli`) with `Cargo.lock`. |

---

## 4. Module Dependency Rules (Enforced by Tests)

### Python Dependency Direction (0 Circular Imports)
```text
app.py -> backend/app_factory.py -> backend/routers/* + backend/websocket.py
       -> backend/dependencies.py + backend/services/* + backend/schemas/*
       -> backend/runtime.py + db.py + runtime_guards.py + backend/logging_config.py
       -> database/repositories/* -> database/{connection,serializers,defaults}.py
```
- **Routers MUST NOT execute raw SQL or call `db.get_conn()` / `execute()`** (enforced by `test_routers_do_not_bypass_repository_layer`). Add repository methods under `database/repositories/` and re-export in `db.py`.
- **`database/` MUST NOT import `backend/`, `worker.py`, `trade_hub.py`, or `app.py`.**
- **`runtime_guards.py` and `backend/logging_config.py` MUST remain stdlib-only** (zero local imports) to prevent import cycles across workers and backend services.
- **Zero circular imports and zero unused top-level imports** across all production Python modules (enforced by `test_zero_circular_python_imports` and `test_zero_unused_top_level_imports`).

### JavaScript Dependency Direction (Strictly Acyclic 7-Layer DAG)
```text
L6: main.js
L5: bindings.js
L4: websocket.js, events.js
L3: navigation.js, auth.js, dashboard.js, trackstats_modals.js, trackstats.js,
    accounts.js, settings.js, proxies.js, trade.js, owner_tools.js
L2: games/apl.js, games/choptree.js
L1: components.js
L0: state.js, format.js, api.js, settings_schema.js
```
- Modules may only import from **strictly lower layers** (or same-layer acyclic helpers like `trackstats.js -> trackstats_modals.js`).
- Never introduce reverse imports to avoid cycles; register cross-feature callbacks on `hooks` in `static/js/state.js` and wire them once in `static/js/main.js` (enforced by `test_es_module_graph_acyclic_and_complete`).

---

## 5. Coding Conventions

- **Python:** Use `from __future__ import annotations`, explicit parameter/return type annotations (always keep `-> dict` or concrete response annotations on hot FastAPI endpoints like `GET /api/state` to preserve Pydantic v2's Rust serialization fast path), and clean docstrings on public functions.
- **Entrypoints & Façades:** Keep `app.py` under 120 lines and `db.py` under 220 lines (enforced by `test_entrypoint_and_facade_are_lightweight`).
- **JavaScript:** Use native ES Modules (`import`/`export`), `escHtml()` on all user/game-supplied strings interpolated into HTML templates, and explicit exports. Avoid monolithic function growth (decompose new views into focused helpers rather than expanding `renderTrackStatsView`).
- **CSS:** Edit the domain stylesheet under `static/css/*.css` corresponding to the feature; preserve exact cascade order across `static/styles.css` and `static/index.html`.
- **Packaging Note:** `vps_worker.py` depends on `config.py`, `proxy_bridge.py`, and `runtime_guards.py`. Avoid adding `backend.*` imports into standalone remote worker scripts (`vps_worker.py`, `colab_worker.py`).

---

## 6. API Compatibility Requirements

- Preserve all **82 HTTP routes** and **`/ws`** paths, HTTP methods, query parameters, and JSON response keys unless a breaking change is explicitly requested.
- Define all request bodies as Pydantic v2 models under `backend/schemas/`.
- Enforce consistent authorization on every non-public route:
  - Owner-only routes: `require_owner(request)`.
  - Authenticated routes: `require_user(request)` + resource ownership (`check_account_access`, `check_vault_access`, `validate_vault_scope(..., is_owner=...)`, `_require_proxy_access`).
  - Member quota routes: `enforce_member_tab_quota(...)`.
  - Remote & hot-reload routes: `verify_ingest_token(...)` or `verify_internal_hot_auth(...)` (localhost-only).
- Never leak owner-only fields (`host`, `scripts`, `remote_nodes`, `vault.script_id`, `profile.script_id`, `ram_mb`/`cpu_pct`, gateway quota/host/IP metadata) in Member `/api/state` or `/ws` snapshots (`backend/services/state_service.py`).
- Preserve WebSocket close codes (`4401` unauthenticated, `4403` banned) and live snapshot keys.

---

## 7. Database & Encryption Compatibility Requirements

- Always access SQLite through `database.connection.get_conn()` or `with db.connection_scope():` (use `connection_scope()` for multi-query read paths like `/api/state` and `/ws` to avoid repeated connection opens).
- All SQL queries MUST use `?` parameter binding; never interpolate user-controlled values into SQL strings.
- All schema changes in `database/schema.py` and `database/migrations.py` MUST be **additive, idempotent (`IF NOT EXISTS`), and non-destructive**. Never drop tables, reset user rows, or break single-call `init_db()` on fresh or legacy SQLite files.
- **Encryption Guardrail:** Never modify `vault.py`'s AES-256-GCM key derivation (`data/.master.key` / `ROVE_PANEL_KEY`), 12-byte nonce format, or base64 framing, and **never rotate or replace existing production keys**.
- Re-export any new public repository function in `database/repositories/__init__.py`, `database/__init__.py`, and `db.py` (`__all__`).

---

## 8. Frontend Component & State Management Conventions

- **Component Organization:**
  - Keep `static/index.html` `<link rel="stylesheet">` tags (exact manifest order) and `<link rel="modulepreload">` hints synchronized whenever adding/renaming files under `static/css/` or `static/js/`.
  - Bind every inline HTML or template `on*=` handler explicitly on `window` inside `static/js/bindings.js` (enforced by `test_inline_html_handlers_all_defined`).
  - Isolate game-specific sprites, parsers, and renderers under `static/js/games/` rather than branching inside generic components.
- **Rendering & Performance:**
  - Only render the active view on WebSocket ticks and tab switches via `renderActiveView()` (`static/js/websocket.js`).
  - Route high-frequency container updates through `patchHtmlKeepScroll(el, html, cacheKey)` and `store._htmlCache` instead of raw `.innerHTML =` writes or `.innerHTML !==` reads.
  - Register top-level DOM event listeners exclusively in `static/js/events.js` under the `_eventsBound` idempotent guard to prevent duplicate listeners.
- **State Management:**
  - Store all mutable UI state in `store` (`static/js/state.js`) with explicit initial types (e.g., `liveGphTracker: new Map()`, `visibleTiers: loadVisibleTiers()` returning a `Set`, `_htmlCache: {}`).
  - Do not introduce new module-load side effects that mutate `store`; prefer explicit initialization in `state.js` or `main.js`.

---

## 9. Error Handling, Logging & Sensitive Data Protection

- **HTTP Errors:** Raise FastAPI `HTTPException` with accurate 4xx status codes and concise messages. Never echo raw internal exceptions, local file paths, or credentials in HTTP 500 responses (`backend/exceptions.py` returns `{"detail": "Internal server error."}`).
- **No Silent Swallows:** Do not add bare `except Exception: pass` blocks in `backend/` or `database/`. Log unexpected errors with `get_logger("<module>").debug/warning/exception(...)`.
- **Secret Redaction:** Always use `backend.logging_config.get_logger("<name>")` (which attaches `SecretRedactionFilter` and `RedactingFormatter` to mask Roblox cookies, proxy credentials, and auth headers even inside tracebacks). Pass external/proxy error strings through `redact_secrets(...)` before logging or emitting UI events (`worker.py`, `backend/services/proxy_service.py`).
- **Sensitive Files & Credentials:**
  - **NEVER** read, display, export, decrypt, modify, or commit real files under `data/` (`panel.db`, `.master.key`, `.owner.key`, `.ingest.token`, `.session.secret`, `runtime_secrets/`, `runtime_scripts/`), `.env*`, backups, or credential dumps.
  - Write newly generated secret files via `_write_private_text()` (`0o600` on POSIX + `lock_file_permissions()`), keep `SECRETS_DIR` and `SCRIPTS_DIR` locked, and zero-overwrite temporary cookie, script, and manifest files before unlinking.
  - Preserve defensive HTTP response headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `/api/*` `Cache-Control: no-store`), server-side session expiry (`SESSION_MAX_AGE_SECONDS`), constant-time token comparisons (`hmac.compare_digest` / `secrets.compare_digest`), and opt-in `NAATH_COOKIE_SECURE=1`.

---

## 10. Testing Requirements

- **Isolation Mandatory:** Every automated test MUST run against an isolated `tempfile.TemporaryDirectory` (`tests/asgi_client.py:create_isolated_temp_env`) using synthetic data and dummy credentials. Never touch production `data/`, spawn live Roblox sessions, or contact external servers.
- **Required Commands Before Finishing Code Changes:**
  ```powershell
  # 1. Python syntax & bytecode check
  .\.venv\Scripts\python.exe -m compileall -q app.py config.py db.py vault.py worker.py proxy_bridge.py trade_hub.py urnetwork.py vps_worker.py colab_worker.py runtime_guards.py backend database tests

  # 2. Full isolated Python + Node ESM regression, parity, architecture & security suite
  .\.venv\Scripts\python.exe -m unittest discover -s tests -v

  # 3. Rust workspace offline tests (required whenever touching naath-engine/)
  cd naath-engine; cargo test --workspace --offline
  ```
- **Regression Discipline:** Every bug fix requires a dedicated regression test in `tests/` proving failure before the fix and pass after.

---

## 11. Documentation & Git Workflow

- **Documentation Sync:** Keep `README.md`, `ARCHITECTURE.md`, `KNOWN_ISSUES.md`, and `AGENTS.md` aligned with actual file counts, routes, env vars, DB schema/indexes, and test commands in the same commit as structural changes.
- **Branching & Commits:**
  - Never commit directly to `main`; work on a dedicated branch (`feat/*`, `fix/*`, `refactor/*`).
  - Verify `git status` and `git diff` before every commit so zero sensitive files, `data/`, `.env`, or temporary scratch files enter Git.
  - Never force-push, delete active release/backup branches, or run destructive Git commands (`reset --hard`, `clean -fd`) without explicit user approval.
  - Before merging major releases into `main`: create a local backup branch (`backup/pre-refactor-YYYYMMDD-HHMMSS`), back up `data/panel.db` via SQLite's online `backup()` API + off-host `.master.key`, merge with `--no-ff` to preserve history, and re-run the full regression suite on `main`.

---

## 12. Definition of Done

A change is **Done** only when all of the following are verified with concrete evidence:

1. Existing modules and helpers were reused (no duplicated business logic, no unjustified new dependencies).
2. Module dependency rules hold (0 circular imports in Python/JS, 0 router→SQLite bypasses, 0 unused top-level Python imports, 0 JS static scope leaks).
3. Backward compatibility is preserved (existing API/WS contracts, SQLite schema/data, `vault.py` encryption, and UI markup compatibility intact).
4. Security & data protection invariants hold (no secret leaks in logs/errors/responses, proper RBAC & ownership guards, `.gitignore` hygiene).
5. New or updated regression tests cover the change using isolated synthetic environments.
6. All relevant automated test commands were executed and passed (`exit code 0`), with real observed counts reported.
7. Affected documentation (`README.md`, `ARCHITECTURE.md`, `KNOWN_ISSUES.md`, `AGENTS.md`) matches the final code.
8. `git status` and `git diff` were inspected and contain zero unintended changes or sensitive files.
9. Any functionality that could not be verified offline (e.g., live Roblox sessions, external proxies, manual desktop browser clicks) is explicitly disclosed.
