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

        # Verify Chop a Tree auto-physics detection reads real vault/user game settings without error
        self.assertFalse(worker._choptree_needs_physics(user_id=None, vault_id=None))
        cur = db.get_game_settings(user_id=None, vault_id=None)
        cur["features"]["ctAutoTutorial"] = True
        db.save_game_settings(cur, user_id=None, vault_id=None)
        self.assertTrue(worker._choptree_needs_physics(user_id=None, vault_id=None))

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

        # Static cookieless CDN hosts bypass paid residential proxy; auth/game APIs NEVER bypass
        for cdn_host in (
            "tr.rbxcdn.com",
            "c4.rbxcdn.com",
            "setup.rbxcdn.com",
            "contentdelivery.roblox.com",
            "clientsettings.roblox.com",
            "clientsettingscdn.roblox.com",
            "thumbnails.roblox.com",
            "ecsv2.roblox.com",
        ):
            self.assertTrue(proxy_bridge.is_cdn_direct_host(cdn_host), f"Expected CDN bypass for {cdn_host}")
        for auth_host in (
            "auth.roblox.com",
            "users.roblox.com",
            "gamejoin.roblox.com",
            "apis.roblox.com",
            "games.roblox.com",
            "assetdelivery.roblox.com",
            "encodedassetdelivery.roblox.com",
            "www.roblox.com",
            "economy.roblox.com",
            "trades.roblox.com",
            "ipinfo.io",
        ):
            self.assertFalse(proxy_bridge.is_cdn_direct_host(auth_host), f"Must NOT bypass proxy for {auth_host}")

        bridge = proxy_bridge.SmartProxyBridge(resolve_upstream=lambda _aid: (None, None))
        self.assertTrue(bridge.cdn_bypass)
        self.assertEqual(bridge.direct_cdn_bytes, 0)
        self.assertEqual(bridge.proxied_bytes, 0)

    def test_trade_hub_offline_status_contract(self) -> None:
        fm = worker.FleetManager(self.vault, ingest_token="nf_test_tok", local_port=8080)
        th = trade_hub.TradeHubManager(fm)
        st = th.get_status(user_id=1)
        self.assertFalse(st["active"])
        self.assertEqual(st["status"], "idle")
        self.assertIn("filters", st)
        self.assertIn("installed_places", st)
        self.assertIn(127888232241302, st["installed_places"])
        self.assertIn(86473586185495, st["installed_places"])

        rec_code, snd_code = trade_hub.resolve_trade_scripts(86473586185495)
        self.assertIn("[TRADE_READY]", rec_code)
        self.assertIn("EggGame", rec_code)
        self.assertIn('"answer"', rec_code)
        self.assertIn('"ready"', rec_code)
        self.assertIn("[TRADE_DONE]", snd_code)
        self.assertIn('"offer"', snd_code)
        self.assertIn("TimePoints", snd_code)
        self.assertIn("Chocolate", snd_code)
        self.assertIn("PetId", snd_code)
        self.assertIn("EggId", snd_code)
        self.assertIn("Secured", snd_code)

        # Verify Chop a Tree default filters include real tradeable keys
        for k in ("timepoints", "chocolate", "eggs", "pets", "mutated_fruits", "all_fruits", "protect_team"):
            self.assertIn(k, trade_hub.CHOPTREE_DEFAULT_TRADE_FILTERS)
        self.assertTrue(trade_hub.CHOPTREE_DEFAULT_TRADE_FILTERS["timepoints"])
        self.assertFalse(trade_hub.CHOPTREE_DEFAULT_TRADE_FILTERS["all_fruits"])

        # Verify TradeHubManager._build_trade_script injects walk-only anti-ban tutorial for Chop a Tree (ZERO teleports)
        ct_built = th._build_trade_script(86473586185495, {"allowed_usernames": []}, rec_code)
        self.assertIn("NAATH_CHOPTREE_AUTO_TUTORIAL", ct_built)
        self.assertIn("hum:MoveTo", ct_built)
        self.assertNotIn("PivotTo(", ct_built)
        self.assertNotIn(".CFrame =", ct_built)
        self.assertIn("NAATH_TRADE_CONFIG", ct_built)
        apl_built = th._build_trade_script(127888232241302, {"allowed_usernames": []}, "-- apl body")
        self.assertNotIn("NAATH_CHOPTREE_AUTO_TUTORIAL", apl_built)
        self.assertIn("NAATH_TRADE_CONFIG", apl_built)

    def test_choptree_trackstats_luau_guards(self) -> None:
        from pathlib import Path
        import re

        src = (Path(__file__).resolve().parent.parent / "scripts" / "choptree_trackstats.luau").read_text(
            encoding="utf-8"
        )
        # Ensure anti-pollution guards exist (no blind MAX overwrite, timer rejection, noise/shop rejection)
        self.assertIn("isTimeOrNoiseText", src)
        self.assertIn("isNoiseKey", src)
        self.assertIn("isInsideNonHudContainer", src)
        self.assertIn("if prio > curPrio then", src)
        self.assertNotIn("if stats[bucket] == nil or n > stats[bucket] then", src)

        # Ensure live _G.NAATH_SETTINGS hot-reload controls + verified auto-actions are wired
        self.assertIn("_G.NAATH_SETTINGS", src)
        self.assertIn("decodeCollectionAttr", src)
        for key in (
            "ctTrackTimePoints",
            "ctTrackCashAndForce",
            "ctTrackEggsAndPets",
            "ctTrackBackpackTools",
            "ctStallAlert",
            "ctPrimaryMetric",
            "ctTargetTimePoints",
            "ctReportIntervalSec",
            "ctStallAlertMin",
            "ctAutoDaily",
            "ctAutoFreeGift",
            "ctAutoOfflineClaim",
            "ctAutoClaimQuests",
            "ctAutoEquipBestPets",
            "ctAutoTutorial",
            "ctAutoChop",
            "ctAutoBuyAxe",
            "ctAutoBuyMounts",
            "ctAutoUpgradeGarden",
            "ctRedeemCodes",
            "ctTimePointsReserve",
            "ctCashReserve",
            "ctActionIntervalSec",
        ):
            self.assertIn(key, src, f"Missing live setting key {key} in choptree_trackstats.luau")
        for rem in ("FreeGift", "OfflineEarnings", "Daily", "ClaimQuest", "EquipBestPets", "TreeChop", "AxeShop", "MountShop", "Garden", "Code"):
            self.assertIn(f'"{rem}"', src, f"Missing verified EggGame remote {rem} in choptree_trackstats.luau")

        # Basic Lua block balance check for all Chop a Tree scripts (ignoring comment lines and quoted strings)
        scripts_dir = Path(__file__).resolve().parent.parent / "scripts"
        for fname in (
            "choptree_trackstats.luau",
            "choptree_remote_scanner.luau",
            "choptree_tutorial.luau",
            "choptree_trade_receiver.luau",
            "choptree_trade_sender.luau",
        ):
            fsrc = (scripts_dir / fname).read_text(encoding="utf-8")
            cleaned = re.sub(r'--[^\n]*|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', " ", fsrc)
            # Anti-ban regression guard: ZERO CFrame/PivotTo teleports allowed in any Chop a Tree script!
            self.assertNotIn("PivotTo(", cleaned, f"Forbidden teleport PivotTo() found in {fname}")
            self.assertNotIn(".CFrame =", cleaned, f"Forbidden teleport .CFrame = found in {fname}")
            openers = len(re.findall(r"\b(?:function|if|for|while)\b", cleaned))
            ends = len(re.findall(r"\bend\b", cleaned))
            self.assertEqual(openers, ends, f"Unbalanced Lua blocks in {fname}: {openers} vs {ends}")


if __name__ == "__main__":
    unittest.main()
