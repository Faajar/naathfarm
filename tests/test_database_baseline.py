"""Phase 0/3 Baseline Regression Tests: Database schema, repositories, encryption, and idempotency.

Strictly uses isolated temporary SQLite databases — never reads or modifies production `data/panel.db`.
"""

from __future__ import annotations

import copy
from pathlib import Path
import sqlite3
import tempfile
import unittest

import config
import db
from vault import CookieVault


EXPECTED_TABLES = {
    "accounts",
    "scripts",
    "profiles",
    "telemetry",
    "game_settings",
    "proxies",
    "games",
    "vaults",
    "provider_configs",
    "users",
    "license_keys",
    "user_game_settings",
    "vault_game_settings",
}

EXPECTED_DB_FUNCTIONS = {
    "get_conn",
    "init_db",
    "list_accounts",
    "get_account_with_secret",
    "add_account",
    "update_account_meta",
    "delete_account",
    "delete_demo_accounts",
    "upsert_remote_account",
    "set_account_status",
    "update_telemetry",
    "list_scripts",
    "get_script",
    "save_script",
    "delete_script",
    "set_profile_script",
    "set_vault_script",
    "is_no_script_settings",
    "resolve_effective_script_id",
    "list_profiles",
    "get_profile",
    "save_profile",
    "delete_profile",
    "get_game_settings",
    "list_vault_game_settings",
    "save_game_settings",
    "delete_vault_game_settings",
    "list_proxies",
    "get_proxy",
    "add_proxy",
    "update_proxy_health",
    "add_proxy_bytes",
    "set_account_proxy",
    "rotate_account_session_salt",
    "add_provider_bytes",
    "toggle_proxy",
    "delete_proxy",
    "clear_proxies",
    "get_provider_config",
    "save_provider_config",
    "delete_provider_config",
    "list_games",
    "get_game",
    "save_game",
    "set_game_enabled",
    "delete_game",
    "list_vaults",
    "get_vault",
    "save_vault",
    "delete_vault",
    "move_account_to_vault",
    "count_users",
    "get_user_by_id",
    "get_user_by_username",
    "get_user_by_email",
    "get_user_by_login",
    "create_user",
    "claim_legacy_data_for_owner",
    "list_users_admin",
    "update_user_admin",
    "create_license_keys",
    "list_license_keys",
    "delete_license_key",
    "redeem_license_key",
}


class DatabaseBaselineTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="naath_db_test_")
        self._orig_db = db.DB_PATH
        self._orig_cfg_db = config.DB_PATH
        self._orig_master = config.MASTER_KEY_PATH
        self._orig_secrets = config.SECRETS_DIR

        base = Path(self._tmp.name)
        db.DB_PATH = base / "test_panel.db"
        config.DB_PATH = db.DB_PATH
        config.MASTER_KEY_PATH = base / ".master.key"
        config.SECRETS_DIR = base / "runtime_secrets"
        if hasattr(db, "set_db_path"):
            db.set_db_path(db.DB_PATH)
        # Note: Baseline db.py requires 2nd init_db() on fresh DB due to vaults_new rebuild ordering (KNOWN_ISSUES.md #1)
        db.init_db()
        db.init_db()

    def tearDown(self) -> None:
        db.DB_PATH = self._orig_db
        config.DB_PATH = self._orig_cfg_db
        config.MASTER_KEY_PATH = self._orig_master
        config.SECRETS_DIR = self._orig_secrets
        if hasattr(db, "set_db_path"):
            db.set_db_path(self._orig_db)
        self._tmp.cleanup()

    def test_public_db_api_surface_preserved(self) -> None:
        missing = [fn for fn in sorted(EXPECTED_DB_FUNCTIONS) if not callable(getattr(db, fn, None))]
        self.assertEqual(missing, [], f"Missing public db functions: {missing}")

    def test_schema_tables_and_idempotent_init(self) -> None:
        db.init_db()  # Must remain idempotent
        conn = sqlite3.connect(db.DB_PATH)
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue(EXPECTED_TABLES.issubset(tables), f"Missing tables: {EXPECTED_TABLES - tables}")
            vault_cols = {r[1] for r in conn.execute("PRAGMA table_info(vaults)")}
            self.assertIn("script_id", vault_cols)
            self.assertIn("proxy_mode", vault_cols)
            self.assertIn("proxy_countries_json", vault_cols)
            user_cols = {r[1] for r in conn.execute("PRAGMA table_info(users)")}
            self.assertIn("email", user_cols)
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        finally:
            conn.close()

    def test_users_keys_and_email_login(self) -> None:
        self.assertEqual(db.count_users(), 0)
        uid = db.create_user("owner_test", "hash_owner", role="owner", max_tabs=1200, email="Owner@Gmail.com")
        self.assertEqual(db.count_users(), 1)
        by_name = db.get_user_by_login("OWNER_TEST")
        by_email = db.get_user_by_login("owner@gmail.com")
        self.assertIsNotNone(by_name)
        self.assertIsNotNone(by_email)
        self.assertEqual(by_name["id"], uid)
        self.assertEqual(by_email["id"], uid)
        self.assertTrue(by_name["is_owner"])

        mid = db.create_user("member_one", "hash_mem", role="member", max_tabs=0, email="member1@gmail.com")
        keys = db.create_license_keys(tabs=15, duration_days=7, count=1, note="synthetic")
        self.assertEqual(len(keys), 1)
        redeemed = db.redeem_license_key(mid, keys[0]["code"])
        self.assertEqual(redeemed["max_tabs"], 15)
        self.assertIsNotNone(redeemed["expires_at"])

    def test_games_vaults_scripts_and_effective_resolution(self) -> None:
        games = db.list_games(include_disabled=True)
        self.assertGreaterEqual(len(games), 2)
        gid = db.save_game("Synthetic Game", 999999, accent="#f59e0b", mode="universal", notes="test")
        self.assertTrue(db.set_game_enabled(gid, False))
        self.assertFalse(db.get_game(gid)["enabled"])

        sid_a = db.save_script("Script A", "desc A", "print('A')")
        sid_b = db.save_script("Script B", "desc B", "print('B')")
        pid = db.save_profile({"name": "Test Profile", "place_id": 999999, "script_id": sid_a})
        self.assertEqual(db.get_profile(pid)["script_id"], sid_a)

        vid = db.save_vault("Folder One", game_id=gid, proxy_mode="countries", proxy_countries=["SG", "ID"])
        self.assertEqual(db.resolve_effective_script_id(vid, sid_a), sid_a)
        db.set_vault_script(vid, sid_b)
        self.assertEqual(db.resolve_effective_script_id(vid, sid_a), sid_b)
        db.set_vault_script(vid, 0)
        self.assertEqual(db.resolve_effective_script_id(vid, sid_a), 0)
        db.set_vault_script(vid, sid_b)
        self.assertTrue(db.delete_script(sid_b))
        # Deleting script must cleanly clear dangling vault references
        self.assertIsNone(db.get_vault(vid)["script_id"])
        self.assertEqual(db.resolve_effective_script_id(vid, sid_a), sid_a)

    def test_accounts_telemetry_and_vault_encryption(self) -> None:
        v = CookieVault()
        secret = "_|WARNING:-DO-NOT-SHARE-THIS|--SYNTHETIC-TEST-COOKIE-123456"
        enc = v.encrypt(secret)
        self.assertNotIn("SYNTHETIC", enc)
        self.assertEqual(v.decrypt(enc), secret)

        vid = db.save_vault("Main Test")
        aid = db.add_account("bot_alpha", "Main Test", enc, v.fingerprint(secret), vault_id=vid)
        db.set_account_status(aid, "running", "", None)
        db.update_telemetry(
            aid,
            primary_metric="Gems: 50K",
            secondary_metric="Wave 40",
            activity="Farming",
            ram_mb=48.5,
            extra={"gems": 50000, "best_wave": 40, "playtime_coins": 120},
        )
        rows = db.list_accounts()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["label"], "bot_alpha")
        self.assertEqual(rows[0]["extra"]["gems"], 50000)
        self.assertEqual(rows[0]["extra"]["playtime_coins"], 120)

    def test_game_settings_scoping_and_no_script_detection(self) -> None:
        uid = db.create_user("gs_owner", "h", role="owner", max_tabs=100, email="gs@gmail.com")
        vid = db.save_vault("AFK Folder", user_id=uid)
        defaults = db.get_game_settings(user_id=uid, vault_id=vid)
        self.assertEqual(defaults["options"]["summonTier"], "normal")
        self.assertFalse(db.is_no_script_settings(user_id=uid, vault_id=vid))

        no_script_cfg = copy.deepcopy(defaults)
        for k in list(no_script_cfg["features"].keys()):
            no_script_cfg["features"][k] = k in ("keepShinyPets", "keepSummonedSecretInBag")
        no_script_cfg["options"]["mode"] = "No Script (AFK Only)"
        db.save_game_settings(no_script_cfg, user_id=uid, vault_id=vid)
        self.assertTrue(db.is_no_script_settings(user_id=uid, vault_id=vid))
        # Global default remains unaffected
        self.assertFalse(db.is_no_script_settings(user_id=uid, vault_id=None))

        db.delete_vault_game_settings(vid)
        self.assertFalse(db.is_no_script_settings(user_id=uid, vault_id=vid))

    def test_proxies_and_provider_configs(self) -> None:
        pid = db.add_proxy("socks5h://test:pass@127.0.0.1:1080", "socks5h://127.0.0.1:1080", "Custom", "socks5h", "SG", "custom")
        db.update_proxy_health(pid, "healthy", ping_ms=42.5)
        db.add_proxy_bytes(pid, 4096)
        px = db.get_proxy(pid)
        self.assertEqual(px["health"], "healthy")
        self.assertEqual(px["bytes_used"], 4096)

        db.save_provider_config("smart_gateway", "enc_tpl", {"quota_gb": 5.0, "bytes_used": 0, "default_country": "ID"})
        db.add_provider_bytes("smart_gateway", 1024)
        cfg = db.get_provider_config("smart_gateway")
        self.assertEqual(cfg["meta"]["bytes_used"], 1024)


if __name__ == "__main__":
    unittest.main()
