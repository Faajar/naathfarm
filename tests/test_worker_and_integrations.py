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

        # Region auto-expansion: ASIA -> -region-asia, EU & EUROPE -> -region-eu, multi-region pool spread
        flame_tpl = "socks5h://u-country-{country_lower}-mode-static-session-{session}-time-{ttl}:pw@proxy.flameproxies.com:1080"
        exp_eu = proxy_bridge.expand_gateway_template(flame_tpl, account_id=10, session_salt="a1", country="EU", session_ttl_min=1440)
        exp_europe = proxy_bridge.expand_gateway_template(flame_tpl, account_id=10, session_salt="a1", country="EUROPE", session_ttl_min=1440)
        exp_asia = proxy_bridge.expand_gateway_template(flame_tpl, account_id=10, session_salt="a1", country="ASIA", session_ttl_min=1440)
        self.assertIn("-region-eu-", exp_eu)
        self.assertIn("-region-eu-", exp_europe)
        self.assertIn("-region-asia-", exp_asia)
        self.assertNotIn("-country-", exp_eu)
        self.assertNotIn("-country-", exp_europe)

        exp_multi_0 = proxy_bridge.expand_gateway_template(flame_tpl, account_id=2, session_salt="a1", country="ASIA,EU", session_ttl_min=1440)
        exp_multi_1 = proxy_bridge.expand_gateway_template(flame_tpl, account_id=3, session_salt="a1", country="ASIA,EU", session_ttl_min=1440)
        self.assertIn("-region-asia-", exp_multi_0)
        self.assertIn("-region-eu-", exp_multi_1)

        import urnetwork
        pop_codes = [c["code"] for c in urnetwork.POPULAR_COUNTRIES]
        self.assertEqual(pop_codes[:2], ["ASIA", "EU"])
        for eu_cc in ("NL", "DE", "GB", "FR", "ES", "IT", "PL", "SE", "CH", "IE", "FI", "AT"):
            self.assertIn(eu_cc, pop_codes)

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

        # Ensure live _G.NAATH_SETTINGS zero-restart hot-reload hook + verified auto-actions are wired
        self.assertIn("_G.NAATH_SETTINGS", src)
        self.assertIn("_G.__NAATH_APPLY_SETTINGS = function()", src)
        self.assertIn("readLiveBalances", src)
        self.assertIn("inspectFruitMeta", src)
        self.assertIn("compareFruitCandidates", src)
        self.assertIn("findPriorityGroundFruit", src)
        self.assertIn("decodeCollectionAttr", src)
        # Ensure lexical declaration order: horizDist must be defined before findStandingTree
        self.assertLess(src.index("local function horizDist("), src.index("local function findStandingTree("))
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
            "ctAutoCollectMutated",
            "ctAutoCollectBestFruit",
            "ctAutoCollectFruits",
            "ctIncludeGiantAsMutated",
            "ctKeepMutatedFruits",
            "ctFruitPriority",
            "ctMutatedFruitFilter",
            "ctFruitMaxWalkDist",
            "ctWalkSpeed",
            "ctAutoFeedIncubator",
            "ctAutoHatchEggs",
            "ctAutoTrain",
            "ctAutoBuyAxe",
            "ctAutoBuyMounts",
            "ctAutoUpgradeGarden",
            "ctAutoUpgradeTrain",
            "ctRedeemCodes",
            "ctTimePointsReserve",
            "ctCashReserve",
            "ctActionIntervalSec",
        ):
            self.assertIn(key, src, f"Missing live setting key {key} in choptree_trackstats.luau")
        for rem in ("FreeGift", "OfflineEarnings", "Daily", "ClaimQuest", "EquipBestPets", "TreeChop", "HatchEgg", "TrainHit", "TrainUpgrade", "AxeShop", "MountShop", "Garden", "Code"):
            self.assertIn(f'"{rem}"', src, f"Missing verified EggGame remote {rem} in choptree_trackstats.luau")

        # Verify _choptree_needs_physics triggers for all 6 walk-only features, and stays False for pure-claim/shop toggles
        vid_p = db.save_vault("CTPhysCheck", proxy_mode="smart")
        self.assertFalse(worker._choptree_needs_physics(None, vid_p))
        for walk_key in (
            "ctAutoTutorial",
            "ctAutoChop",
            "ctAutoCollectMutated",
            "ctAutoCollectBestFruit",
            "ctAutoCollectFruits",
            "ctAutoFeedIncubator",
            "ctAutoHatchEggs",
            "ctAutoTrain",
        ):
            db.save_game_settings({"features": {walk_key: True}, "options": {}, "tuning": {}}, user_id=None, vault_id=vid_p)
            self.assertTrue(worker._choptree_needs_physics(None, vid_p), f"{walk_key} must auto-enable --physics")
        db.save_game_settings(
            {"features": {"ctAutoDaily": True, "ctAutoUpgradeTrain": True, "ctAutoTutorial": False, "ctAutoChop": False, "ctAutoCollectMutated": False, "ctAutoCollectBestFruit": False, "ctAutoCollectFruits": False, "ctAutoFeedIncubator": False, "ctAutoHatchEggs": False, "ctAutoTrain": False}, "options": {}, "tuning": {}},
            user_id=None,
            vault_id=vid_p,
        )
        self.assertFalse(worker._choptree_needs_physics(None, vid_p))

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

    def test_batch1_auto_swap_tenant_isolation(self) -> None:
        """_try_auto_swap must strictly stay within the failed account's user_id and prefer same vault."""
        import asyncio
        from unittest.mock import AsyncMock

        owner_spare_id = db.add_account("owner_spare", "Owner", "enc", "fp_os", is_spare=True, user_id=None)
        u1 = db.create_user("swap_member_a", "hash1", max_tabs=5)
        u2 = db.create_user("swap_member_b", "hash2", max_tabs=5)
        v1 = db.save_vault("MemA_V1", proxy_mode="smart", user_id=u1)
        v2 = db.save_vault("MemA_V2", proxy_mode="smart", user_id=u1)
        failed_a = db.add_account("a_main", "MemA_V1", "enc", "fp_a1", vault_id=v1, user_id=u1)
        spare_a_v2 = db.add_account("a_spare_v2", "MemA_V2", "enc", "fp_a2", is_spare=True, vault_id=v2, user_id=u1)
        spare_a_v1 = db.add_account("a_spare_v1", "MemA_V1", "enc", "fp_a3", is_spare=True, vault_id=v1, user_id=u1)
        failed_b = db.add_account("b_main", "Default", "enc", "fp_b1", user_id=u2)
        owner_main = db.add_account("owner_main", "Owner", "enc", "fp_om", user_id=None)

        fm = worker.FleetManager(self.vault, ingest_token="tok", local_port=8080)
        fm.start_single = AsyncMock()  # type: ignore[method-assign]

        # 1) Member B has NO spares -> must NEVER steal Member A's or Owner's spare
        asyncio.run(fm._try_auto_swap(failed_b, 1, dry_run=True))
        fm.start_single.assert_not_awaited()

        # 2) Member A has spares in V2 and V1 -> must pick same-vault V1 spare first
        asyncio.run(fm._try_auto_swap(failed_a, 1, dry_run=True))
        fm.start_single.assert_awaited_once_with(spare_a_v1, 1, dry_run=True)

        # 3) Owner main (user_id=None) picks Owner spare, never Member A's spare
        fm.start_single.reset_mock()
        asyncio.run(fm._try_auto_swap(owner_main, 1, dry_run=True))
        fm.start_single.assert_awaited_once_with(owner_spare_id, 1, dry_run=True)

        # 4) Once Owner spare is running, Owner must NOT steal Member A's idle spare
        db.set_account_status(owner_spare_id, "running", "")
        fm.start_single.reset_mock()
        asyncio.run(fm._try_auto_swap(owner_main, 1, dry_run=True))
        fm.start_single.assert_not_awaited()
        self.assertNotEqual(spare_a_v2, owner_spare_id)

    def test_batch1_trade_hub_whitelist_threadsafe_quota_and_stop(self) -> None:
        """Verify Banker strict whitelist derivation, thread-safe handle_script_line, quota cap, and await cancel."""
        import asyncio
        import threading
        from collections import deque
        from unittest.mock import AsyncMock

        # 1) Whitelist derivation: all valid usernames -> strict; any placeholder/custom -> safe fallback
        a1 = db.add_account("AlphaFarmer99", "G", "enc", "fp_w1")
        a2 = db.add_account("Beta_Farmer02", "G", "enc", "fp_w2")
        a3 = db.add_account("acc_400", "G", "enc", "fp_w3")
        a4 = db.add_account("My Farm #1", "G", "enc", "fp_w4")

        names, unres = trade_hub.derive_allowed_sender_usernames([a1, a2])
        self.assertEqual(unres, 0)
        self.assertEqual(names, ["AlphaFarmer99", "Beta_Farmer02"])

        names_ph, unres_ph = trade_hub.derive_allowed_sender_usernames([a1, a3])
        self.assertEqual(names_ph, [])
        self.assertEqual(unres_ph, 1)

        names_cust, unres_cust = trade_hub.derive_allowed_sender_usernames([a1, a4])
        self.assertEqual(names_cust, [])
        self.assertEqual(unres_cust, 1)

        # 2) Global concurrent sender cap (member quota) respected by _pick_ready_lane & to_dict
        fm = worker.FleetManager(self.vault, ingest_token="tok", local_port=8080)
        fm.stop_single = AsyncMock()  # type: ignore[method-assign]
        th = trade_hub.TradeHubManager(fm)
        lane1 = trade_hub.ReceiverLane(account_id=a1, label="Banker1", status="ready")
        lane2 = trade_hub.ReceiverLane(account_id=a2, label="Banker2", status="ready")
        job = trade_hub.TradeJob(
            user_id=7,
            place_id=127888232241302,
            lanes={a1: lane1, a2: lane2},
            farm_profile_id=None,
            filters=dict(trade_hub.DEFAULT_TRADE_FILTERS),
            batch_size=3,
            max_total_active_senders=1,
            status="running",
            queue=deque([a3, a4]),
        )
        self.assertEqual(job.to_dict()["max_concurrent_senders"], 1)
        self.assertIsNotNone(th._pick_ready_lane(job))
        lane1.active_senders[a3] = 1.0
        self.assertIsNone(th._pick_ready_lane(job))

        # 3) Thread-safe handle_script_line from a worker thread + clean await cancel in stop_sweep
        async def _scenario() -> None:
            th._loop = asyncio.get_running_loop()
            lane_wait = trade_hub.ReceiverLane(account_id=a1, label="BankerWait", status="starting")
            job2 = trade_hub.TradeJob(
                user_id=9,
                place_id=86473586185495,
                lanes={a1: lane_wait},
                farm_profile_id=None,
                filters=dict(trade_hub.CHOPTREE_DEFAULT_TRADE_FILTERS),
                status="starting_receiver",
                queue=deque([a2]),
            )

            async def _sleeper() -> None:
                await asyncio.sleep(30)

            job2.task = asyncio.create_task(_sleeper())
            th._jobs[9] = job2
            th._account_to_user[a1] = 9

            results: list[bool] = []

            def _bg() -> None:
                ok = th.handle_script_line(
                    a1,
                    '[TRADE_READY] {"role":"receiver","user_id":555,"username":"BankerBot","job_id":"job-xyz-123","pos":[10.5,4.0,150.0]}',
                )
                results.append(ok)

            t = threading.Thread(target=_bg)
            t.start()
            t.join(timeout=3.0)
            await asyncio.sleep(0.05)  # allow call_soon_threadsafe callback to run on loop

            self.assertEqual(results, [True])
            self.assertEqual(lane_wait.status, "ready")
            self.assertEqual(lane_wait.user_id, 555)
            self.assertEqual(lane_wait.username, "BankerBot")
            self.assertEqual(lane_wait.receiver_pos, [10.5, 4.0, 150.0])
            self.assertEqual(job2.status, "running")

            # stop_sweep must await cancellation so task is already done upon return
            st = await th.stop_sweep(9)
            self.assertEqual(st["status"], "stopped")
            self.assertTrue(job2.task.done())

        asyncio.run(_scenario())

    def test_batch1_vps_worker_no_script_override_respected(self) -> None:
        """VpsWorkerAgent.resolve_tab_script must honor explicit empty script_code (No Script / AFK Only)."""
        prof = {"script_id": 5, "script_hash": "abc123", "script_code": "print('farm')"}
        # Explicit No-Script per-account payload must NOT fall back to profile script
        code, sid, shash = vps_worker.VpsWorkerAgent.resolve_tab_script(
            {"script_id": None, "script_hash": "", "script_code": ""},
            prof,
        )
        self.assertEqual((code, sid, shash), ("", None, ""))

        # Legacy payload omitting script_code key still falls back to profile script
        code2, sid2, shash2 = vps_worker.VpsWorkerAgent.resolve_tab_script({"account_id": 1}, prof)
        self.assertEqual((code2, sid2, shash2), ("print('farm')", 5, "abc123"))

        # Explicit per-account custom script overrides profile script
        code3, sid3, shash3 = vps_worker.VpsWorkerAgent.resolve_tab_script(
            {"script_id": 9, "script_hash": "fff999", "script_code": "print('custom')"},
            prof,
        )
        self.assertEqual((code3, sid3, shash3), ("print('custom')", 9, "fff999"))

    def test_batch2_remote_fleet_persistence_proxy_tracking_and_log_rotation(self) -> None:
        """Verify SQLite remote fleet persistence across restarts, VPS proxy byte tracking, and log rotation."""
        aid = db.add_account("vps_acc_1", "VPS", "enc", "fp_vps1")
        db.save_provider_config("smart_gateway", "enc_gw", {"provider_name": "TestGW", "quota_gb": 10.0, "bytes_used": 0})
        db.upsert_remote_tab_assignment(aid, "VPS-Ubuntu-1", 3)

        # New FleetManager instance simulates panel restart -> must hydrate remote node/profile mapping
        fm = worker.FleetManager(self.vault, ingest_token="tok", local_port=8080)
        self.assertIn(aid, fm._remote_account_ids)
        self.assertEqual(fm._remote_account_node.get(aid), "VPS-Ubuntu-1")
        self.assertEqual(fm._remote_account_profile.get(aid), 3)

        # Remote proxy & CDN savings reporting updates both in-memory counters and smart_gateway provider bytes
        fm.register_remote_heartbeat("VPS-Ubuntu-1", cpus=32, ram_used_gb=8.0, ram_total_gb=64.0, active_tabs=1)
        fm.record_remote_proxy_traffic("VPS-Ubuntu-1", proxy_bytes_delta=125_000, direct_cdn_bytes_delta=900_000)
        self.assertEqual(fm._remote_proxied_bytes, 125_000)
        self.assertEqual(fm._remote_direct_cdn_bytes, 900_000)
        gw = db.get_provider_config("smart_gateway")
        self.assertIsNotNone(gw)
        self.assertGreaterEqual(int((gw["meta"] or {}).get("bytes_used") or 0), 125_000)

        # Stopping remote tab clears persisted assignment cleanly
        fm.enqueue_remote_stop(aid)
        self.assertEqual(db.list_remote_tab_assignments(), [])

        # Log rotation caps >2MB per-account log files while preserving newest lines
        orig_logs_dir = worker.LOGS_DIR
        try:
            tmp_logs = Path(self._tmp.name) / "logs"
            tmp_logs.mkdir(parents=True, exist_ok=True)
            worker.LOGS_DIR = tmp_logs
            mw = worker.ManagedWorker(account_id=aid, profile_id=1)
            lf = tmp_logs / f"acc_{aid}.log"
            lf.write_bytes((b"[00:00:00] old line padding 0123456789\n") * 65_000)  # > 2.4 MB
            self.assertGreater(lf.stat().st_size, 2 * 1024 * 1024)
            mw.append_log("newest-sentinel-line")
            self.assertLess(lf.stat().st_size, 700 * 1024)
            self.assertIn("newest-sentinel-line", lf.read_text(encoding="utf-8", errors="replace"))
        finally:
            worker.LOGS_DIR = orig_logs_dir

    def test_folder_game_auto_resolves_account_profile(self) -> None:
        """Switching Folder game or moving accounts auto-syncs & resolves the folder game's Launch Profile."""
        games = db.list_games(include_disabled=True)
        apl_game = next(g for g in games if int(g.get("place_id") or 0) == 127888232241302)
        univ_game = next(g for g in games if int(g.get("place_id") or 0) == 0)
        apl_prof_id = (
            int(apl_game["default_profile_id"])
            if apl_game.get("default_profile_id") is not None
            else db.save_profile({"name": "APL Test Profile", "place_id": 127888232241302})
        )

        ct_prof_id = db.save_profile({"name": "Chop a Tree Test Profile", "place_id": 86473586185495})
        ct_game_id = db.save_game(
            name="Chop a Tree",
            place_id=86473586185495,
            default_profile_id=ct_prof_id,
        )
        self.assertNotEqual(apl_prof_id, ct_prof_id)

        v_apl = db.save_vault("FolderAPL", game_id=int(apl_game["id"]), proxy_mode="smart")
        v_ct = db.save_vault("FolderCT", game_id=int(ct_game_id), proxy_mode="smart")
        v_univ = db.save_vault("FolderUniv", game_id=int(univ_game["id"]), proxy_mode="smart")

        # 1. Newly added account into Chop a Tree folder gets Chop a Tree profile automatically
        aid = db.add_account("auto_prof_acc", "FolderCT", "enc", "fp-auto-prof", vault_id=v_ct)
        acc = db.get_account_with_secret(aid)
        self.assertEqual(acc["profile_id"], ct_prof_id)
        self.assertEqual(db.resolve_account_profile_id(acc, fallback_profile_id=apl_prof_id), ct_prof_id)

        # 2. Moving account to APL folder auto-updates its profile_id to APL
        self.assertTrue(db.move_account_to_vault(aid, v_apl))
        acc = db.get_account_with_secret(aid)
        self.assertEqual(acc["profile_id"], apl_prof_id)
        self.assertEqual(db.resolve_account_profile_id(acc, fallback_profile_id=ct_prof_id), apl_prof_id)

        # 3. Changing folder's game from APL -> Chop a Tree auto-updates all accounts inside
        db.save_vault("FolderAPL", game_id=int(ct_game_id), vault_id=v_apl)
        acc = db.get_account_with_secret(aid)
        self.assertEqual(acc["profile_id"], ct_prof_id)
        self.assertEqual(db.resolve_account_profile_id(acc, fallback_profile_id=apl_prof_id), ct_prof_id)

        # 4. Universal folder falls back cleanly to explicit fallback_profile_id
        self.assertTrue(db.move_account_to_vault(aid, v_univ))
        acc = db.get_account_with_secret(aid)
        self.assertEqual(db.resolve_account_profile_id(acc, fallback_profile_id=apl_prof_id), apl_prof_id)


if __name__ == "__main__":
    unittest.main()
