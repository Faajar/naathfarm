# NaathFarm — Refactoring Progress Tracker

- **Active Branch:** `refactoring`
- **Baseline (`main`) Commit:** `8665e64c55451832dc9c0f63bd091acc713966fd`

| Phase | Scope | Status | Test Evidence |
|---|---|---|---|
| **Phase 0** | Baseline audit, dependency map, `REFACTOR_PLAN.md`, `KNOWN_ISSUES.md`, isolated baseline regression tests (`tests/`) | **DONE** | `14/14` unittest passing in `1.37s` (isolated temp DB + ASGI HTTP/WS + JS/CSS parity) |
| **Phase 1** | Frontend ES Modules (`static/js/`) & modular CSS (`static/css/`) | **PENDING** | — |
| **Phase 2** | Backend FastAPI modular architecture (`backend/` routers, services, schemas, deps) | **PENDING** | — |
| **Phase 3** | Database modularization (`database/` connection, schema, migrations, repositories) | **PENDING** | — |
| **Phase 4** | Cross-cutting modularity & separation of concerns | **PENDING** | — |
| **Phase 5** | Code quality, dead-code/unused-import cleanup, typing & logging | **PENDING** | — |
| **Phase 6** | Full parity audit, circular-dependency check, final documentation (`ARCHITECTURE.md`, `README.md`, `REFACTOR_REPORT.md`) | **PENDING** | — |

## Phase Log
### Phase 0 — Completed
- Verified clean working tree on non-`main` branch `refactoring` at `8665e64`.
- Mapped all 83 FastAPI routes, 13 SQLite tables, 66 `db.py` public functions, 260 JS functions, 162 inline HTML/template handlers, and 38 CSS sections.
- Built zero-dependency isolated test suite (`tests/asgi_client.py`, `tests/test_database_baseline.py`, `tests/test_api_contract_baseline.py`, `tests/test_frontend_parity.py`).
- Discovered and documented 2 pre-existing baseline bugs in `KNOWN_ISSUES.md` without modifying `main` or silently altering business logic.
