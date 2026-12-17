# NaathFarm — Defensive Application Security & Data Protection Review

**Date:** 2026-12-17  
**Scope:** Refactored branch `refactoring` (starting from commit `09a892f`) compared against baseline `main` (`8665e64c55451832dc9c0f63bd091acc713966fd`)  
**Methodology:** Static source and configuration review, AST/endpoint authorization audit, dependency inventory, `.gitignore` & Git tracking audit, and isolated local regression tests using synthetic data and dummy credentials only.  
**Data Protection Guarantee:** No production database (`data/panel.db`), master key (`data/.master.key`), owner key, ingest token, session secret, `.env` file, or real user credential was read, decrypted, exported, rotated, migrated, or transmitted during this review. No live workers were launched and no external services were probed.

---

## 1. Executive Summary

The multi-phase refactoring preserved NaathFarm's core cryptographic primitives (`vault.py` has **0 diff lines** against `main`), PBKDF2-HMAC-SHA256 password hashing, constant-time token comparisons, SQL parameterization, and role-scoped state filtering.

The review identified **one High-severity regression introduced during Phase 2 refactoring** (`SEC-01`: raw exception echoing in the global HTTP 500 fallback handler in `backend/exceptions.py`) and **eight pre-existing defense-in-depth and configuration gaps** (`SEC-02` through `SEC-09`). All safe, backward-compatible defensive fixes were implemented without altering encryption keys, database schemas, user data, or API contracts, and verified with a new isolated security regression suite (`tests/test_security_controls.py`).

---

## 2. Reviewed Controls (Baseline vs. Refactored Parity)

| Control Domain | Baseline (`main` @ `8665e64`) | Refactored (`refactoring`) | Parity & Verification Status |
|---|---|---|---|
| **Encryption Compatibility** | AES-256-GCM (`AESGCM`), 32-byte random `.master.key` or `SHA-256(ROVE_PANEL_KEY)`, 12-byte random nonce per encrypt, non-reversible `SHA-256[:10]` fingerprints, zero-fill overwrite before deleting temp cookie files (`vault.py`). | `vault.py` is **bit-for-bit identical** to `main` (`git diff main -- vault.py` = 0 lines). All existing encrypted cookies, passwords, proxies, and gateway templates remain 100% decryptable. | **PRESERVED (Verified)** |
| **Password & Token Cryptography** | PBKDF2-HMAC-SHA256 (200,000 iterations, 16-byte random salt); constant-time `hmac.compare_digest` / `secrets.compare_digest` for passwords, HMAC session cookies, `X-Owner-Key`, `nf_owner_session`, and `X-Ingest-Token`. | Identical cryptographic algorithms in `backend/services/auth_service.py` and `backend/dependencies.py`. Upgraded local `SmartProxyBridge` auth check (`proxy_bridge.py:332`) to `secrets.compare_digest` and enforced server-side `iat` session expiration (`SEC-02`). | **HARDENED (Verified)** |
| **Authorization & Tenant Isolation** | 83 HTTP/WS routes: 76 guarded (`require_owner`, `require_user`, `verify_ingest_token`, `verify_internal_hot_auth`, WS cookie check), 7 public auth/index routes. Role-based redaction in `/api/state` and `/ws`. | All 83 routes audited and verified. Closed `validate_vault_scope()` edge case where non-owners could previously reach unclaimed `user_id=None` vaults via `/api/game-settings` (`SEC-05b`). | **HARDENED (Verified)** |
| **Sensitive Data Handling** | `list_accounts` excludes `encrypted_cookie` and `encrypted_password`; `list_proxies(include_secret=False)` excludes `encrypted_url`; `public_user` excludes `password_hash`; `/api/state` excludes `encrypted_secret` and owner-only proxy quotas for members; `mask_proxy_display` masks proxy credentials and URnetwork subdomain tokens. | Preserved across `database/repositories/*` and `backend/services/state_service.py`. Verified via automated `/api/state` leakage test (`test_06`). | **PRESERVED (Verified)** |
| **Secret Redaction in Logs & Events** | No centralized log/event redaction filter; subprocess stdout/exceptions were stored verbatim in `ManagedWorker.append_log`, `data/logs/acc_*.log`, and `FleetManager.push_event`. | Added `redact_secrets()`, `SecretRedactionFilter`, and `RedactingFormatter` in `backend/logging_config.py`, plus redaction in `worker.py` (`append_log`, `push_event`, `append_remote_logs`) and `backend/services/proxy_service.py` (`SEC-07`). | **HARDENED (Verified)** |
| **Error Message Sanitization** | FastAPI default 500 handler did not return raw exception strings. Several 400/500 route handlers echoed `str(exc)`. | Fixed Phase 2 regression in `backend/exceptions.py` (`SEC-01`), sanitized 500 details in `backend/routers/system.py`, and redacted proxy template error echoes in `backend/services/proxy_service.py` (`SEC-07`). | **HARDENED (Verified)** |
| **Database Integrity & SQL Injection** | SQLite WAL mode, `PRAGMA foreign_keys=ON`, parameterized `?` queries, non-destructive column migrations. | All 11 dynamic SQL call sites in `database/` verified to interpolate only hardcoded column/table constants or `?` placeholder counts (zero user input). `connection_scope()` guarantees automatic commit/rollback on exception. | **PRESERVED (Verified)** |
| **File Permissions & Temp Secret Cleanup** | `lock_directory_permissions(SECRETS_DIR)` (`0o700` POSIX / private `icacls` ACL on Windows); `lock_file_permissions` (`0o600` / user ACL) on keys & cookie files; zero-fill wipe on temp cookie files. | Added atomic POSIX `0o600` secret creation (`_write_private_text` in `backend/runtime.py`), locked `SCRIPTS_DIR` in `config.py`, locked & securely wiped runtime wrapped `.luau` scripts (which embed `ingest_token`) in `worker.py`, and expanded NaathEngine manifest wipe to full file size (`SEC-05`). | **HARDENED (Verified)** |
| **Safe Default Configurations & Headers** | Binds `127.0.0.1:8080` by default (`ROVE_PANEL_HOST`); local `SmartProxyBridge` binds `127.0.0.1` with random per-process auth secret; `HttpOnly` + `SameSite=Lax` cookies; `ssl.create_default_context()` everywhere (zero `CERT_NONE`). | Preserved localhost defaults and strict TLS verification. Added `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `/api/*` `Cache-Control: no-store` (`SEC-03`), and opt-in `NAATH_COOKIE_SECURE=1` for HTTPS reverse proxies (`SEC-08`). | **HARDENED (Verified)** |
| **Repository Hygiene & `.gitignore`** | Zero tracked secrets, keys, `.env`, or DB files in `git ls-files`. `.gitignore` covered `data/`, `*.db*`, `*.key`, `*.token`, `.env*`. | Confirmed zero tracked sensitive files. Expanded `.gitignore` with `*.secret`, `*.db-journal`, `*.sqlite*-wal/shm`, `*.bak`, `*.backup`, `backups/`, `logs/`, `*.pem/p12/pfx`, and `*cookies*.txt` / `*accounts*.txt` / `*proxies*.txt` (`SEC-04`). | **HARDENED (Verified)** |
| **Dependency Hygiene** | Open `>=` version floors in `requirements.txt`; locked `naath-engine/Cargo.lock`; GitHub release downloads for `rove` without checksum verification. | Documented installed package baseline and upgrade/pinning recommendations (`SEC-06`). Preserved compatibility without introducing new dependencies. | **DOCUMENTED (Open)** |
| **Backup & Recovery Readiness** | No documented backup workflow for WAL-mode `panel.db` + `.master.key`. | Added verified SQLite WAL online backup procedure (`sqlite3.Connection.backup()`) + `.master.key` co-backup runbook below and verified online backup integrity in `test_08` (`SEC-09`). | **DOCUMENTED (Verified)** |

---

## 3. Observed Configuration & Code Issues

### `SEC-01` [HIGH] — Unhandled HTTP 500 Exception Disclosure *(Refactoring Phase 2 Regression — FIXED)*
- **Location:** `backend/exceptions.py:16-22`
- **Observation:** The centralized `@app.exception_handler(Exception)` added during Phase 2 returned `JSONResponse(status_code=500, content={"detail": f"Internal server error: {exc}"})`, leaking raw Python exception messages (local filesystem paths, SQLite schema/error messages, or upstream proxy URLs) directly to HTTP clients. On `main`, unhandled exceptions did not echo `{exc}` in JSON responses.
- **Remediation Applied:** Sanitized the client response to `{"detail": "Internal server error."}` while continuing to log full redacted diagnostics server-side via `logger.exception(...)`.

### `SEC-02` [MEDIUM] — Missing Server-Side Session Expiration Enforcement *(Pre-existing — FIXED)*
- **Location:** `backend/services/auth_service.py:59-78`
- **Observation:** `create_session_token()` embeds `"iat": int(time.time())` and `set_session_cookie()` sets browser cookie `max_age=86400 * 30`, but `parse_session_token()` never checked `iat`. A stolen or replayed `nf_session` token remained valid indefinitely past 30 days.
- **Remediation Applied:** Enforced `SESSION_MAX_AGE_SECONDS = 86400 * 30` (and a 300-second future clock-skew limit) inside `parse_session_token()`. Valid active sessions remain seamlessly compatible; expired or future-skewed tokens are rejected server-side.

### `SEC-03` [MEDIUM] — Missing Defensive HTTP Security & API No-Store Headers *(Pre-existing — FIXED)*
- **Location:** `backend/app_factory.py:33-38`
- **Observation:** Middleware set `Cache-Control: no-store` only for `/` and `/static/*`, leaving sensitive `/api/*` JSON responses (e.g., `/api/accounts/export-cookies`, `/api/remote/info`, `/api/state`) without `Cache-Control: no-store`, and omitted standard browser defense headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
- **Remediation Applied:** Added `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: no-referrer` on all responses, plus `Cache-Control: no-store` on `/api/*` responses.

### `SEC-04` [MEDIUM] — Incomplete `.gitignore` Coverage for Backups, Secrets & Export Dumps *(Pre-existing — FIXED)*
- **Location:** `.gitignore`
- **Observation:** `git check-ignore` confirmed that files such as `cookies.txt`, `exported_accounts.txt`, `my_proxies.txt`, `*.secret` (outside `data/`), `*.db-journal`, `*.sqlite-wal`/`*.sqlite3-wal`, `*.bak`/`*.backup`, `backups/`, `logs/`, and TLS key/cert files (`*.pem`, `*.p12`, `*.pfx`) were not ignored and could be committed accidentally.
- **Remediation Applied:** Added all missing defensive patterns to `.gitignore` and verified coverage with `test_07_gitignore_covers_sensitive_files_and_backups`.

### `SEC-05` [MEDIUM] — Secret File Permission Window, Uncleaned Runtime Scripts & `validate_vault_scope` Consistency *(Pre-existing — FIXED)*
- **Locations:** `backend/runtime.py:25-60`, `config.py:27-32`, `worker.py:893-898,1202-1280,1472-1485`, `backend/dependencies.py:132-141`, `backend/routers/game_settings.py:17-58`
- **Observations:**
  1. **POSIX Creation Race (`SEC-05a`):** `_load_or_create_secret()` and `rotate_ingest_token()` wrote `.owner.key`, `.ingest.token`, and `.session.secret` via `Path.write_text()` (default umask `0o644` on Unix) before calling `lock_file_permissions()`.
  2. **Runtime Script Exposure (`SEC-05c`):** `config.ensure_dirs()` did not restrict `SCRIPTS_DIR`, and `worker.py` wrote wrapped `.luau` scripts (containing `X-Ingest-Token`) to `SCRIPTS_DIR` without locking permissions or zero-wiping/unlinking them on worker exit. Additionally, `worker.py` only zero-overwrote 64 bytes of the NaathEngine JSON manifest (containing plaintext cookies/proxies) instead of the full file size, and initialized `ps_link_path` inside `try:` (risking `UnboundLocalError` in `finally:`).
  3. **Vault Scope Mismatch (`SEC-05b`):** `validate_vault_scope(vault_id, uid)` allowed `vault_row.get("user_id") in (None, uid)` even for non-owner members, whereas `check_vault_access()` strictly denies non-owners access to `user_id=None` vaults.
- **Remediation Applied:**
  - Added atomic POSIX `0o600` creation helper `_write_private_text()` in `backend/runtime.py` (never touches or rotates existing keys).
  - Locked `SCRIPTS_DIR` in `config.ensure_dirs()`, applied `lock_file_permissions(script_path)` + full zero-wipe/unlink in `worker.py` `finally:`, zero-wiped full `manifest_path.stat().st_size` bytes, and initialized `ps_link_path = None` before `try:`.
  - Updated `validate_vault_scope(..., is_owner=...)` and all three call sites in `backend/routers/game_settings.py` so non-owners strictly require `vault.user_id == user["id"]` while Owner retains legacy unclaimed vault compatibility.

### `SEC-06` [MEDIUM] — Unpinned Python Dependencies & Unverified External Binary Downloads *(Pre-existing — OPEN / RECOMMENDED)*
- **Locations:** `requirements.txt`, `backend/services/binary_service.py:13-38`, `naath-engine/crates/naath-core/src/transport.rs:193-200`
- **Observations:**
  1. `requirements.txt` uses open lower bounds (`fastapi>=0.115.0`, `cryptography>=43.0.0`, etc.) without a pinned lockfile or hashes (`pip freeze` / `uv.lock` / `--require-hashes`).
  2. `download_worker_binary_sync()` downloads `rove` release artifacts from GitHub over HTTPS without verifying a pinned SHA-256 checksum.
  3. `naath-engine/Cargo.lock` pins Rust crates cleanly, though `naath-core` emits 2 deprecation warnings for `rustls::crypto::ring::default_provider` and `ClientConfig::builder()`.
- **Disposition:** Documented as operational hardening recommendations below (not modified automatically to avoid breaking custom binary tags or user environments).

### `SEC-07` [LOW-MEDIUM] — Potential Credential Leakage in Logs, Events & Error Echoes *(Pre-existing — FIXED)*
- **Locations:** `backend/logging_config.py`, `backend/routers/system.py:27-40`, `backend/services/proxy_service.py:78,136`, `worker.py:64-74,698-746`
- **Observation:** Unfiltered exception strings, worker stdout lines, or malformed proxy gateway templates could echo `.ROBLOSECURITY` / `_|WARNING:...` cookies, `scheme://user:pass@host` proxy URLs, or `X-Ingest-Token`/`X-Owner-Key` values into `data/logs/acc_*.log`, WebSocket event feeds, or HTTP error responses.
- **Remediation Applied:** Implemented `redact_secrets()`, `SecretRedactionFilter`, and `RedactingFormatter` (protecting both log messages AND formatted tracebacks), applied redaction to `ManagedWorker.append_log`, `FleetManager.push_event`, `FleetManager.append_remote_logs`, and `proxy_service.py`, and sanitized HTTP 500 details in `backend/routers/system.py`.

### `SEC-08` [LOW-MEDIUM] — Cookie `Secure` Attribute for HTTPS Reverse-Proxy Deployments *(Pre-existing — HARDENED)*
- **Locations:** `backend/services/auth_service.py:98-115`, `backend/routers/auth.py:136-144`
- **Observation:** `nf_session` and `nf_owner_session` cookies omit the `Secure` flag by default so `http://127.0.0.1:8080` works out of the box, but had no switch to enforce `Secure` when deployed behind an HTTPS reverse proxy (Nginx/Caddy/Cloudflare Tunnel).
- **Remediation Applied:** Added opt-in `NAATH_COOKIE_SECURE=1` (`is_cookie_secure()`), preserving `False` by default for localhost HTTP compatibility while allowing one-env-var hardening on HTTPS hosts.

### `SEC-09` [LOW] — Non-Constant-Time Local Bridge Auth & Undocumented WAL Backup Procedure *(Pre-existing — FIXED / DOCUMENTED)*
- **Locations:** `proxy_bridge.py:332`, operational backup procedure
- **Observations:**
  1. `SmartProxyBridge._extract_account_id` compared `pwd != self.secret` directly instead of `secrets.compare_digest`.
  2. Copying `data/panel.db` naively while the app is running in SQLite WAL mode risks incomplete snapshots (missing uncommitted pages in `panel.db-wal`), and backing up `panel.db` without `data/.master.key` makes encrypted cookies/passwords/proxies permanently unrecoverable.
- **Remediation Applied:** Switched `proxy_bridge.py:332` to `secrets.compare_digest(pwd, self.secret)` and added the verified Backup & Recovery Runbook below.

---

## 4. Severity Classification Summary

| ID | Severity | Origin | Component | Status | Verification |
|---|---|---|---|---|---|
| `SEC-01` | **High** | Refactoring Phase 2 | `backend/exceptions.py` | **Fixed** | `test_security_controls.py::test_01` |
| `SEC-02` | **Medium** | Pre-existing | `backend/services/auth_service.py` | **Fixed** | `test_security_controls.py::test_04` |
| `SEC-03` | **Medium** | Pre-existing | `backend/app_factory.py` | **Fixed** | `test_security_controls.py::test_03` |
| `SEC-04` | **Medium** | Pre-existing | `.gitignore` | **Fixed** | `test_security_controls.py::test_07` |
| `SEC-05` | **Medium** | Pre-existing | `backend/runtime.py`, `backend/dependencies.py`, `backend/routers/game_settings.py`, `config.py`, `worker.py` | **Fixed** | `test_security_controls.py::test_05`, `test_06` |
| `SEC-06` | **Medium** | Pre-existing | `requirements.txt`, `backend/services/binary_service.py`, `naath-engine` | **Open (Advisory)** | Static audit + `pip list` + `cargo test` |
| `SEC-07` | **Low-Medium** | Pre-existing | `backend/logging_config.py`, `backend/routers/system.py`, `backend/services/proxy_service.py`, `worker.py` | **Fixed** | `test_security_controls.py::test_01`, `test_02` |
| `SEC-08` | **Low-Medium** | Pre-existing | `backend/services/auth_service.py`, `backend/routers/auth.py` | **Fixed (Opt-in)** | `test_security_controls.py::test_04` |
| `SEC-09` | **Low** | Pre-existing | `proxy_bridge.py`, Backup Runbook | **Fixed / Documented** | `test_security_controls.py::test_08` |

---

## 5. Data Safety Recommendations & Backup / Recovery Runbook

### 5.1 Safe Online SQLite WAL Backup & Key Co-Backup
Because NaathFarm stores encrypted credentials in WAL-mode SQLite (`data/panel.db` + `data/panel.db-wal`) encrypted under `data/.master.key` (or `ROVE_PANEL_KEY`), **never** copy `data/panel.db` with a plain file copy while the server is running and **never** lose `data/.master.key`:

1. **Create a consistent online snapshot (safe while NaathFarm is running)** using Python's built-in `sqlite3.Connection.backup()` API into an outside-repo backup folder:
   ```python
   import sqlite3
   src = sqlite3.connect("data/panel.db")
   dst = sqlite3.connect("backups/panel_YYYYMMDD.db")
   with dst:
       src.backup(dst)
   dst.close()
   src.close()
   ```
2. **Verify backup integrity immediately:**
   ```python
   import sqlite3
   conn = sqlite3.connect("backups/panel_YYYYMMDD.db")
   assert conn.execute("PRAGMA integrity_check;").fetchone()[0] == "ok"
   conn.close()
   ```
3. **Co-backup the Master Key separately and encrypted:**
   - Store `data/.master.key` (or your `ROVE_PANEL_KEY` passphrase) in an encrypted password manager / secrets vault **separate** from the database backup file.
   - **Never** commit `backups/`, `data/.master.key`, or `panel.db` to Git.
4. **Recovery procedure:**
   - Stop NaathFarm before restoring.
   - Remove stale `data/panel.db-wal` and `data/panel.db-shm`, place the verified `panel_YYYYMMDD.db` at `data/panel.db`, ensure the matching `data/.master.key` (or `ROVE_PANEL_KEY`) is in place with restricted owner-only permissions, and restart NaathFarm.

### 5.2 Deployment & Operational Hardening Recommendations
- **HTTPS Reverse Proxy:** Keep `ROVE_PANEL_HOST=127.0.0.1` and terminate TLS at a reverse proxy (Caddy/Nginx/Cloudflare Tunnel). Set `NAATH_COOKIE_SECURE=1` in the service environment so browsers never transmit `nf_session` or `nf_owner_session` over plaintext HTTP.
- **Rate Limiting on Public Hosts:** If exposing NaathFarm outside localhost/LAN, place reverse-proxy rate limiting (e.g., 10 req/min per IP) on `/api/auth/login`, `/api/auth/register`, and `/api/auth/owner-login`.
- **Dependency Pinning:** Generate a locked `requirements.lock` from the verified `.venv` (`fastapi==0.168.1`, `uvicorn==0.57.0`, `cryptography==51.0.1`, `psutil==7.2.2`, `pydantic==2.14.4`, `starlette==1.10.0`) for reproducible server installs.
- **Binary Verification:** When upgrading `ROVE_RELEASE_TAG`, verify the downloaded `rove` / `rove.exe` SHA-256 hash against the upstream release before executing on production hosts.

---

## 6. Verification Evidence

All tests ran in isolated temporary directories with synthetic data and dummy credentials only:

1. **Encryption Baseline Diff (`vault.py`):**
   - Command: `git diff main -- vault.py`
   - Result: **0 lines changed** (100% bit-for-bit encryption compatibility preserved).
2. **Tracked File Hygiene:**
   - Command: `git ls-files` scanned for `data/`, `.db`, `.key`, `.token`, `.secret`, `.env`, `.log`, `cookie`, `credential`.
   - Result: **0 sensitive files tracked** (only benign sprite asset `static/apl_sprites/pets/pet_monkey.png` matched substring `key`).
3. **Python Syntax Compilation:**
   - Command: `.venv\Scripts\python.exe -m compileall -q app.py config.py db.py vault.py worker.py proxy_bridge.py trade_hub.py urnetwork.py vps_worker.py runtime_guards.py backend database tests`
   - Result: **Exit code 0** (all modules compiled cleanly).
4. **Full Automated Regression & Security Suite (Python + Node ES Modules):**
   - Command: `.venv\Scripts\python.exe -m unittest discover -s tests -v`
   - Result: **`Ran 45 tests` — `OK` (45/45 passing)**, including:
     - `tests/test_security_controls.py` (`8/8` tests: 500 sanitization & traceback redaction, `redact_secrets` + `SecretRedactionFilter` + worker/event redaction, defensive HTTP security headers, server-side session expiry + `NAATH_COOKIE_SECURE`, cross-tenant IDOR & unclaimed-vault `validate_vault_scope` isolation, AES-256-GCM nonce uniqueness + zero `/api/state` leak + isolated temp cookie wipe, 21-path `.gitignore` check via `git check-ignore`, and online SQLite WAL `backup()` + `PRAGMA integrity_check`).
     - `tests/test_api_contract_baseline.py` (`4/4`), `tests/test_architecture_integrity.py` (`9/9`, verifying 0 circular imports and 0 unused top-level imports), `tests/test_database_baseline.py` (`9/9`), `tests/test_frontend_parity.py` (`5/5`), `tests/test_frontend_regressions.py` (`6/6`), `tests/test_worker_and_integrations.py` (`4/4`).
5. **OpenAPI & Behavioral Parity vs. `main`:**
   - Command: `.venv\Scripts\python.exe <scratch>/qa_api_diff.py`
   - Result: **`OpenAPI paths: main=71, refactoring=71 — EXACT 100% OPENAPI PATH, METHOD, PARAM & REQUEST-BODY MATCH!`** (only the 3 known `main` baseline bug fixes in `vault_create`, `vault_update`, `folder_script_profile` differ as documented in `FUNCTIONAL_PARITY_REPORT.md`).
6. **Rust Workspace Offline Tests:**
   - Command: `cargo test --workspace --offline` in `naath-engine/`
   - Result: **6/6 passing (`naath-core`), 0 failed**.

---

## 7. Remaining Limitations

1. **No In-App Login Brute-Force Throttling:** `/api/auth/login`, `/api/auth/owner-login`, and `/api/auth/register` do not implement in-memory IP rate limiting or account lockout; localhost-only deployments are low risk, while internet-facing deployments should enforce rate limits at the reverse proxy.
2. **Localhost HTTP Default:** `NAATH_COOKIE_SECURE` defaults to `False` to preserve out-of-the-box `http://127.0.0.1:8080` usability; operators must explicitly set `NAATH_COOKIE_SECURE=1` behind HTTPS.
3. **Content-Security-Policy (CSP) Not Yet Added:** Because `static/index.html` relies on inline `onclick="..."` event handlers (preserved intentionally to avoid UI redesign during refactoring) and Google Fonts stylesheets, a strict `script-src 'self'` CSP without `'unsafe-inline'` would break existing buttons and was intentionally deferred until inline handlers are migrated to `addEventListener`.
4. **External Binary Checksum Verification (`SEC-06`):** `backend/services/binary_service.py` does not yet check a pinned SHA-256 digest after downloading `rove` releases from GitHub.
5. **Windows ACL Best-Effort Behavior:** `config._apply_windows_private_acl` invokes `icacls` with `check=False` and silent `OSError` handling so restricted Windows accounts do not crash startup; verify ACLs explicitly on shared multi-user Windows servers.
6. **Rust `rustls` Deprecation Warnings:** `naath-engine/crates/naath-core/src/transport.rs` uses deprecated `rustls::crypto::ring::default_provider` / `ClientConfig::builder()`; functional and passing tests today, but worth updating before the next major `rustls` upgrade.
