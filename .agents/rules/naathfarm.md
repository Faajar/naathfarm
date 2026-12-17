---
trigger: always_on
description: NaathFarm workspace engineering guardrails, module boundaries, data safety rules, and verification commands.
---

# NaathFarm Workspace Rules

Follow the full permanent engineering guide in `AGENTS.md`. Enforce these non-negotiable workspace invariants on every task:

## Architecture & Module Boundaries
- Preserve the zero-build stack (Python 3.14, FastAPI, Vanilla JS Native ES Modules, Modular CSS, SQLite WAL, Rust `naath-engine/`). Do not add pip/npm/Cargo dependencies without explicit approval.
- Keep `app.py` (< 120 LOC) and `db.py` (< 220 LOC) lightweight; place HTTP routes in `backend/routers/`, schemas in `backend/schemas/`, business logic in `backend/services/`, and SQLite queries in `database/repositories/` (re-exported via `db.py`).
- Never call `db.get_conn()` or execute raw SQL inside `backend/routers/`.
- Keep `database/` free of `backend/`/`worker.py` imports, and keep `runtime_guards.py` and `backend/logging_config.py` stdlib-only.
- Maintain strictly acyclic imports in both Python (`backend/`, `database/`, root) and JavaScript (`static/js/` L6→L0); route cross-feature JS callbacks through `hooks` in `static/js/state.js` and bind inline `on*=` handlers in `static/js/bindings.js`.
- Keep `static/index.html` CSS `<link>` order synchronized with `static/styles.css` and `<link rel="modulepreload">` synchronized with `static/js/**/*.js`.
- Reuse existing modules before creating new ones; avoid duplicated business logic and unnecessary global state; keep game-specific UI isolated in `static/js/games/`.

## Data Protection & Compatibility
- **Never** read, print, export, decrypt, rotate, reset, migrate, or commit real files in `data/` (`panel.db`, `.master.key`, `.owner.key`, `.ingest.token`, `.session.secret`), `.env*`, backups, or credential dumps.
- Never alter `vault.py` AES-256-GCM encryption format or rotate existing keys.
- All SQLite schema updates in `database/schema.py` / `database/migrations.py` must be additive, idempotent, parameterized, and non-destructive.
- Preserve HTTP/WebSocket backward compatibility, Owner/Member RBAC guards (`backend/dependencies.py`), sanitized HTTP 500 responses (`backend/exceptions.py`), and secret redaction (`backend.logging_config.redact_secrets` + `get_logger`).

## Testing, Verification & Git Safety
- Run tests strictly in isolated temp directories with synthetic data (`tests/asgi_client.py`); never launch live Roblox sessions or hit external services during automated tests.
- Add regression tests for every confirmed bug fix and run before claiming completion:
  - `.\.venv\Scripts\python.exe -m compileall -q app.py config.py db.py vault.py worker.py proxy_bridge.py trade_hub.py urnetwork.py vps_worker.py colab_worker.py runtime_guards.py backend database tests`
  - `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`
  - `cd naath-engine; cargo test --workspace --offline` *(when modifying Rust files)*
- Never claim tests passed without running them and observing exit code 0; explicitly report any unverified live runtime paths.
- Keep `README.md`, `ARCHITECTURE.md`, `KNOWN_ISSUES.md`, and `AGENTS.md` synchronized with structural changes.
- Never commit directly to `main`, never force-push, and never use destructive Git commands without explicit user confirmation.
