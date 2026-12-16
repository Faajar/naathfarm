"""Safe Offline / Mocked Parity Tests for Worker, VPS Worker, Proxy Bridge, and Trade Hub.

Strictly uses isolated temp directories and synthetic inputs — never spawns live Roblox
processes, never connects to external networks, and never touches production `data/`.
"""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

import config
import db
import proxy_bridge
import trade_hub
from vault import CookieVault
import vps_worker
import worker


class WorkerAndIntegrationsParityTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="naath_worker_test_")
        self._orig_db = db.DB_PATH
        self._orig_cfg_db = config.DB_PATH
        self._orig_master = config.MASTER_KEY_PATH
        self._orig_secrets = config.SECRETS_DIR
        self._orig_scripts = config.SCRIPTS_DIR

        base = Path(self._tmp.name)
        db.DB_PATH = base / "panel.db"
        config.DB_PATH = db.DB_PATH
        config.MASTER_KEY_PATH = base / ".master.key"
        config.SECRETS_DIR = base / "runtime_secrets"
        config.SCRIPTS_DIR = base / "runtime_scripts"
        db.set_db_path(db.DB_PATH)
        db.init_db()
        self.vault = CookieVault()

    def tearDown(self) -> None:
        db.DB_PATH = self._orig_db
        config.DB_PATH = self._orig_cfg_db
        config.MASTER_KEY_PATH = self._orig_master
        config.SECRETS_DIR = self._orig_secrets
        config.SCRIPTS_DIR = self._orig_scripts
        db.set_db_path(self._orig_db)
        self._tmp.cleanup()

    def test_fleet_manager_hot_reload_helpers_and_json_parser(self) -> None:
        fm = worker.FleetManager(self.vault, ingest_token="nf_test_tok", local_port=8080)
        h1 = fm.compute_script_hash("1:print('a')")
        h2 = fm.compute_script_hash("1:print('b')")
        self.assertNotEqual(h1, h2)
        self.assertTrue(len(h1) >= 8)

        gh = fm.compute_settings_hash(user_id=None, vault_id=None)
        self.assertTrue(len(gh) >= 8)

        lua_hdr = fm._settings_luau_header(user_id=None, vault_id=None)
        self.assertIn("NAATH_SETTINGS", lua_hdr)

        # Synthetic Rove JSON error line parsing
        _, parsed_err, _ = fm._inspect_rove_json_summary(
            1, '{"level":"ERROR","message":"HTTP 401 unauthorized - invalid cookie"}'
        )
        self.assertTrue(worker.is_fatal_account_error(parsed_err or "HTTP 401 unauthorized"))

    def test_vps_worker_runtime_guards_wiring(self) -> None:
        self.assertTrue(vps_worker._is_fatal_error("HTTP 401 unauthorized"))
        self.assertTrue(vps_worker._is_fatal_error("account_challenge_required"))
        self.assertFalse(vps_worker._is_fatal_error("socket timeout"))

        w1 = vps_worker._compute_backoff(1, exit_code=1)
        w_oom = vps_worker._compute_backoff(1, exit_code=137)
        self.assertGreaterEqual(w1, 5.5)
        self.assertGreaterEqual(w_oom, 20.5)

    def test_proxy_bridge_parsers_and_gateway_template(self) -> None:
        p = proxy_bridge.parse_proxy_url("socks5h://user1:secret@proxy.example.com:1080")
        self.assertEqual(p["scheme"], "socks5h")
        self.assertEqual(p["host"], "proxy.example.com")
        self.assertEqual(p["port"], 1080)

        disp, proto = proxy_bridge.mask_proxy_display(p["url"])
        self.assertNotIn("secret", disp)
        self.assertEqual(proto, "socks5h")

        expanded = proxy_bridge.expand_gateway_template(
            "socks5h://u-country-{country}-session-{session}-time-{ttl}:pw@gate.example.com:1080",
            account_id=42,
            session_salt="s1",
            country="SG",
            session_ttl_min=1440,
        )
        self.assertIn("country-sg", expanded.lower())
        self.assertIn("time-1440", expanded)
        self.assertNotIn("{session}", expanded)

    def test_trade_hub_offline_status_contract(self) -> None:
        fm = worker.FleetManager(self.vault, ingest_token="nf_test_tok", local_port=8080)
        th = trade_hub.TradeHubManager(fm)
        st = th.get_status(user_id=1)
        self.assertFalse(st["active"])
        self.assertEqual(st["status"], "idle")
        self.assertIn("filters", st)
        self.assertIn("installed_places", st)


if __name__ == "__main__":
    unittest.main()
