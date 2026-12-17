"""Defensive Application Security & Data Protection regression tests.

Strictly uses isolated temp directories, synthetic dummy credentials, and local ASGI execution.
Never reads production `data/` files, never rotates real keys, and never contacts external hosts.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import time
import unittest

from fastapi import FastAPI

from backend.app_factory import create_app
from backend.exceptions import register_exception_handlers
from backend.logging_config import RedactingFormatter, SecretRedactionFilter, redact_secrets
from backend.services.auth_service import SESSION_MAX_AGE_SECONDS, create_session_token, is_cookie_secure, parse_session_token
from tests.asgi_client import ASGIAppClient, create_isolated_temp_env

ROOT_DIR = Path(__file__).resolve().parent.parent


class SecurityControlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp, cls._data_dir = create_isolated_temp_env()
        cls.app, cls.rt = create_app(force_reinit=True)
        cls.client = ASGIAppClient(cls.app)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_01_unhandled_500_sanitizes_internal_exception_details(self) -> None:
        """SEC-01: Unhandled exceptions must never echo raw exception strings, paths, or credentials."""
        import asyncio
        import io

        mini = FastAPI()
        register_exception_handlers(mini)

        @mini.get("/boom")
        async def _boom():
            raise RuntimeError("sqlite failure at C:/secret/path socks5h://u:supersecret@10.0.0.1:1080")

        # Capture server-side naathfarm.exceptions log output to verify traceback redaction too
        log_buf = io.StringIO()
        mem_handler = logging.StreamHandler(log_buf)
        mem_handler.setFormatter(RedactingFormatter("%(levelname)s %(name)s: %(message)s"))
        mem_handler.addFilter(SecretRedactionFilter())
        exc_logger = logging.getLogger("naathfarm.exceptions")
        exc_logger.addHandler(mem_handler)

        status_code = 0
        chunks: list[bytes] = []

        async def _call_asgi() -> None:
            nonlocal status_code
            scope = {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "GET",
                "scheme": "http",
                "path": "/boom",
                "raw_path": b"/boom",
                "query_string": b"",
                "headers": [(b"host", b"127.0.0.1:8080")],
                "client": ("127.0.0.1", 50000),
                "server": ("127.0.0.1", 8080),
            }
            sent_req = False

            async def receive():
                nonlocal sent_req
                if not sent_req:
                    sent_req = True
                    return {"type": "http.request", "body": b"", "more_body": False}
                return {"type": "http.disconnect"}

            async def send(msg):
                nonlocal status_code
                if msg["type"] == "http.response.start":
                    status_code = int(msg["status"])
                elif msg["type"] == "http.response.body":
                    chunks.append(msg.get("body") or b"")

            try:
                await mini(scope, receive, send)
            except RuntimeError:
                # Starlette's ServerErrorMiddleware sends the 500 response then re-raises to the ASGI server
                pass

        try:
            asyncio.run(_call_asgi())
        finally:
            exc_logger.removeHandler(mem_handler)

        body_text = b"".join(chunks).decode("utf-8")
        self.assertEqual(status_code, 500)
        self.assertEqual(json.loads(body_text), {"detail": "Internal server error."})
        self.assertNotIn("supersecret", body_text)
        self.assertNotIn("C:/secret/path", body_text)
        # Server log must also redact embedded credentials in the traceback!
        logged = log_buf.getvalue()
        self.assertIn("socks5h://***:***@10.0.0.1:1080", logged)
        self.assertNotIn("supersecret", logged)

    def test_02_secret_redaction_helper_and_log_filter(self) -> None:
        """SEC-07: Dummy cookies, proxy credentials, and auth headers must be redacted before logging."""
        sample = (
            "cookie=_|WARNING:-DO-NOT-SHARE-THIS|--SYNTHETIC123 "
            ".ROBLOSECURITY=DUMMYTOK999 "
            "proxy=socks5h://dummy_user:dummy_pass@proxy.example.test:1080 "
            "http=https://alice:pw123@gate.example.test:8443 "
            "X-Ingest-Token: nf_synthetic_ingest_token "
            "Authorization: Bearer synthetic_jwt_token"
        )
        redacted = redact_secrets(sample)
        for leaked in (
            "SYNTHETIC123",
            "DUMMYTOK999",
            "dummy_user",
            "dummy_pass",
            "alice:pw123",
            "nf_synthetic_ingest_token",
            "synthetic_jwt_token",
        ):
            self.assertNotIn(leaked, redacted)
        self.assertIn("[REDACTED_COOKIE]", redacted)
        self.assertIn("socks5h://***:***@proxy.example.test:1080", redacted)
        self.assertIn("https://***:***@gate.example.test:8443", redacted)

        # Benign TrackStats JSON must pass through completely unchanged
        benign = '[TRACKSTATS] {"primary":"Gems: 12,345","secondary":"Power: 1.2M","activity":"Farming"}'
        self.assertEqual(redact_secrets(benign), benign)

        # Verify SecretRedactionFilter redacts structured logging.LogRecord
        rec = logging.LogRecord(
            name="naathfarm.test",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="Failed proxy %s for %s",
            args=("socks5h://bob:s3cr3t@proxy.test:1080", "_|WARNING:-DUMMY-COOKIE"),
            exc_info=None,
        )
        flt = SecretRedactionFilter()
        self.assertTrue(flt.filter(rec))
        formatted = rec.getMessage()
        self.assertNotIn("s3cr3t", formatted)
        self.assertNotIn("DUMMY-COOKIE", formatted)
        self.assertIn("socks5h://***:***@proxy.test:1080", formatted)

        # Verify FleetManager.push_event and ManagedWorker.append_log redact secrets
        self.rt.fleet.push_event(
            "error",
            "Connect failed via socks5h://u1:p1@127.0.0.1:9999 cookie _|WARNING:-FAKE-999",
        )
        latest_ev = self.rt.fleet.events[0]["message"]
        self.assertNotIn("u1:p1", latest_ev)
        self.assertNotIn("FAKE-999", latest_ev)

        from worker import ManagedWorker

        mw = ManagedWorker(account_id=99999, profile_id=None)
        mw.append_log("stdout: https://userx:passx@host.test:443 X-Owner-Key: nf_owner_dummy")
        self.assertNotIn("passx", mw.logs[-1])
        self.assertNotIn("nf_owner_dummy", mw.logs[-1])

    def test_03_defensive_http_security_headers(self) -> None:
        """SEC-03: Responses include X-Content-Type-Options, X-Frame-Options, Referrer-Policy, and API no-store."""
        self.client.clear_cookies()
        r_idx = self.client.get("/")
        self.assertEqual(r_idx.status_code, 200)
        self.assertEqual(r_idx.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(r_idx.headers.get("x-frame-options"), "DENY")
        self.assertEqual(r_idx.headers.get("referrer-policy"), "no-referrer")
        self.assertIn("no-store", r_idx.headers.get("cache-control", ""))

        r_api = self.client.get("/api/auth/me")
        self.assertEqual(r_api.status_code, 200)
        self.assertEqual(r_api.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(r_api.headers.get("x-frame-options"), "DENY")
        self.assertEqual(r_api.headers.get("referrer-policy"), "no-referrer")
        self.assertIn("no-store", r_api.headers.get("cache-control", ""))

    def test_04_session_expiry_and_cookie_secure_flag(self) -> None:
        """SEC-02 & SEC-08: Server-side iat expiration enforced; NAATH_COOKIE_SECURE toggles Secure cookie flag."""
        self.client.clear_cookies()
        setup = self.client.post("/api/auth/setup-owner", {"username": "sec_owner", "password": "OwnerPass123!"})
        self.assertEqual(setup.status_code, 200)
        owner_uid = setup.json()["user"]["id"]

        # Valid freshly minted token works
        valid_tok = create_session_token(owner_uid, "owner")
        self.assertIsNotNone(parse_session_token(valid_tok))

        def _mint_with_iat(uid: int, iat: int) -> str:
            payload = json.dumps({"uid": uid, "role": "owner", "iat": iat}, separators=(",", ":")).encode("utf-8")
            b64 = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
            sig = hmac.new(
                self.rt.session_secret.encode("utf-8"),
                b64.encode("ascii"),
                hashlib.sha256,
            ).hexdigest()
            return f"{b64}.{sig}"

        # Expired token (> 30 days old) MUST be rejected even with valid HMAC signature
        expired_tok = _mint_with_iat(owner_uid, int(time.time()) - SESSION_MAX_AGE_SECONDS - 60)
        self.assertIsNone(parse_session_token(expired_tok))

        # Far-future token (> +5 min skew) MUST be rejected
        future_tok = _mint_with_iat(owner_uid, int(time.time()) + 3600)
        self.assertIsNone(parse_session_token(future_tok))

        # Tampered signature MUST be rejected
        self.assertIsNone(parse_session_token(valid_tok[:-4] + "0000"))

        # NAATH_COOKIE_SECURE defaults False for localhost and turns True when enabled
        prev_env = os.environ.get("NAATH_COOKIE_SECURE")
        try:
            os.environ.pop("NAATH_COOKIE_SECURE", None)
            self.assertFalse(is_cookie_secure())
            os.environ["NAATH_COOKIE_SECURE"] = "1"
            self.assertTrue(is_cookie_secure())
        finally:
            if prev_env is None:
                os.environ.pop("NAATH_COOKIE_SECURE", None)
            else:
                os.environ["NAATH_COOKIE_SECURE"] = prev_env

    def test_05_cross_tenant_idor_and_unclaimed_vault_isolation(self) -> None:
        """SEC-05b: Members cannot access other members' resources or unclaimed (user_id=None) vaults."""
        import db as db_mod

        # Ensure owner exists
        if db_mod.count_users() == 0:
            self.client.clear_cookies()
            self.client.post("/api/auth/setup-owner", {"username": "sec_owner", "password": "OwnerPass123!"})

        # Create Member A and Member B
        self.client.clear_cookies()
        reg_a = self.client.post(
            "/api/auth/register",
            {"username": "tenant_a", "email": "tenant.a@gmail.com", "password": "MemberPass123!"},
        )
        self.assertEqual(reg_a.status_code, 200)
        uid_a = reg_a.json()["user"]["id"]
        vid_a = db_mod.save_vault("Tenant A Folder", proxy_mode="smart", user_id=uid_a)
        acc_a = self.client.post(
            "/api/accounts",
            {"label": "acc_tenant_a", "cookie": "_|WARNING:-DUMMY-COOKIE-TENANT-A", "vault_id": vid_a},
        )
        self.assertEqual(acc_a.status_code, 200)
        aid_a = acc_a.json()["id"]
        px_a = self.client.post(
            "/api/proxies/bulk",
            {"raw_lines": "127.0.0.1:18080:ua:pa", "pool_type": "custom", "group_name": "A"},
        )
        self.assertEqual(px_a.status_code, 200)
        proxy_a_id = db_mod.list_proxies(include_secret=False, pool_type="custom", user_id=uid_a)[0]["id"]

        # Create an unclaimed legacy vault (user_id=None)
        unclaimed_vid = db_mod.save_vault("Legacy Unclaimed Vault", proxy_mode="smart", user_id=None)

        # Register & authenticate as Member B
        self.client.clear_cookies()
        reg_b = self.client.post(
            "/api/auth/register",
            {"username": "tenant_b", "email": "tenant.b@gmail.com", "password": "MemberPass123!"},
        )
        self.assertEqual(reg_b.status_code, 200)

        # Member B MUST get 403 on Member A's accounts, cookie export, logs, vaults, proxies, and game settings
        self.assertEqual(self.client.patch(f"/api/accounts/{aid_a}", {"label": "hijack"}).status_code, 403)
        self.assertEqual(self.client.delete(f"/api/accounts/{aid_a}").status_code, 403)
        self.assertEqual(self.client.get(f"/api/accounts/{aid_a}/logs").status_code, 403)
        self.assertEqual(
            self.client.post("/api/accounts/export-cookies", {"account_ids": [aid_a], "format": "cookie"}).status_code,
            403,
        )
        self.assertEqual(self.client.put(f"/api/vaults/{vid_a}", {"name": "Hijack"}).status_code, 403)
        self.assertEqual(self.client.delete(f"/api/vaults/{vid_a}").status_code, 403)
        self.assertEqual(self.client.patch(f"/api/proxies/{proxy_a_id}", {"enabled": False}).status_code, 403)
        self.assertEqual(self.client.delete(f"/api/proxies/{proxy_a_id}").status_code, 403)
        self.assertEqual(self.client.get(f"/api/game-settings?vault_id={vid_a}").status_code, 403)
        self.assertEqual(self.client.put(f"/api/game-settings?vault_id={vid_a}", {"options": {}}).status_code, 403)

        # Member B MUST also get 403 on unclaimed user_id=None vault game settings!
        self.assertEqual(self.client.get(f"/api/game-settings?vault_id={unclaimed_vid}").status_code, 403)
        self.assertEqual(
            self.client.put(f"/api/game-settings?vault_id={unclaimed_vid}", {"options": {}}).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(f"/api/game-settings/reset?vault_id={unclaimed_vid}").status_code,
            403,
        )

        # Verify Owner STILL has access to the unclaimed legacy vault
        self.client.clear_cookies()
        lg_owner = self.client.post("/api/auth/login", {"username": "sec_owner", "password": "OwnerPass123!"})
        self.assertEqual(lg_owner.status_code, 200)
        self.assertEqual(self.client.get(f"/api/game-settings?vault_id={unclaimed_vid}").status_code, 200)

        # Invalid ingest token rejected on remote/hot endpoints
        self.assertEqual(
            self.client.get("/api/internal/hot/check?script_id=1", headers={"X-Ingest-Token": "wrong"}).status_code,
            401,
        )
        self.assertEqual(
            self.client.post("/api/remote/push", {"node_name": "x", "tabs": []}, headers={"X-Ingest-Token": "wrong"}).status_code,
            401,
        )

    def test_06_encryption_at_rest_and_no_plaintext_state_leak(self) -> None:
        """Verify AES-256-GCM nonce uniqueness, ciphertext storage, temp file wipe, and zero plaintext in /api/state."""
        import db as db_mod

        dummy_cookie = "_|WARNING:-SYNTHETIC-AES-TEST-COOKIE-424242"
        dummy_pw = "SyntheticVaultPass!42"
        ct1 = self.rt.vault.encrypt(dummy_cookie)
        ct2 = self.rt.vault.encrypt(dummy_cookie)
        self.assertNotEqual(ct1, ct2, "AES-GCM must generate a fresh random nonce per encryption")
        self.assertEqual(self.rt.vault.decrypt(ct1), dummy_cookie)
        self.assertNotIn(dummy_cookie, ct1)

        # Verify /api/state never leaks decrypted or encrypted credential columns
        self.client.clear_cookies()
        self.client.post("/api/auth/login", {"username": "sec_owner", "password": "OwnerPass123!"})
        aid = db_mod.add_account(
            label="aes_check_acc",
            group_name="Default",
            encrypted_cookie=ct1,
            encrypted_password=self.rt.vault.encrypt(dummy_pw),
            cookie_fp=self.rt.vault.fingerprint(dummy_cookie),
        )
        state_resp = self.client.get("/api/state")
        self.assertEqual(state_resp.status_code, 200)
        body = state_resp.text
        self.assertNotIn(dummy_cookie, body)
        self.assertNotIn(dummy_pw, body)
        self.assertNotIn("encrypted_cookie", body)
        self.assertNotIn("encrypted_password", body)
        self.assertNotIn("encrypted_url", body)
        self.assertNotIn("encrypted_secret", body)

        # Materialize temp cookie file and verify cleanup wipes & deletes it
        mat_path = self.rt.vault.materialize_cookie_file(aid, ct1)
        self.assertTrue(mat_path.is_relative_to(self._data_dir))
        self.assertTrue(mat_path.is_file())
        self.assertEqual(mat_path.read_text(encoding="utf-8").strip(), dummy_cookie)
        self.rt.vault.cleanup_cookie_file(aid)
        self.assertFalse(mat_path.exists())

    def test_07_gitignore_covers_sensitive_files_and_backups(self) -> None:
        """SEC-04: Verify .gitignore blocks runtime secrets, DB/WAL/SHM/journal files, keys, backups, and dumps."""
        sensitive_paths = [
            "data/panel.db",
            "data/panel.db-wal",
            "data/panel.db-shm",
            "data/.master.key",
            "data/.owner.key",
            "data/.ingest.token",
            "data/.session.secret",
            ".env",
            ".env.production",
            "custom.secret",
            "local.db-journal",
            "local.sqlite-wal",
            "local.sqlite3-shm",
            "panel.db.bak",
            "vault.backup",
            "backups/2026-12-17.db",
            "logs/server.log",
            "certs/server.pem",
            "cookies.txt",
            "exported_accounts.txt",
            "my_proxies.txt",
        ]
        res = subprocess.run(
            ["git", "check-ignore", "--no-index", *sensitive_paths],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        ignored = {line.strip().replace("\\", "/") for line in res.stdout.splitlines() if line.strip()}
        missing = [p for p in sensitive_paths if p not in ignored]
        self.assertEqual(missing, [], f"Sensitive paths NOT covered by .gitignore: {missing}")

    def test_08_online_sqlite_backup_integrity(self) -> None:
        """Verify SQLite WAL online backup API produces a clean, consistent copy without touching source."""
        import db as db_mod

        with tempfile.TemporaryDirectory() as tmp:
            src_path = Path(tmp) / "source.db"
            bak_path = Path(tmp) / "backup.db"
            prev_path = db_mod.get_db_path()
            db_mod.set_db_path(src_path)
            try:
                db_mod.init_db()
                db_mod.add_account(
                    label="backup_probe",
                    group_name="Default",
                    encrypted_cookie=self.rt.vault.encrypt("_|WARNING:-BACKUP-TEST"),
                    cookie_fp="deadbeef01",
                )
                src_conn = sqlite3.connect(src_path)
                bak_conn = sqlite3.connect(bak_path)
                try:
                    src_conn.backup(bak_conn)
                finally:
                    bak_conn.close()
                    src_conn.close()

                verify_conn = sqlite3.connect(bak_path)
                try:
                    integrity = verify_conn.execute("PRAGMA integrity_check;").fetchone()[0]
                    count = verify_conn.execute(
                        "SELECT COUNT(*) FROM accounts WHERE label = 'backup_probe'"
                    ).fetchone()[0]
                finally:
                    verify_conn.close()
                self.assertEqual(integrity, "ok")
                self.assertEqual(count, 1)
            finally:
                db_mod.set_db_path(prev_path)


if __name__ == "__main__":
    unittest.main()
