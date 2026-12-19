"""Phase 0/2 Baseline Regression Tests: Full FastAPI API contract, RBAC, Hot-Reload, and WebSocket parity.

Uses isolated temp directory & synthetic data. Never accesses real credentials or launches live Roblox sessions.
"""

from __future__ import annotations

import json
import unittest

from tests.asgi_client import ASGIAppClient, create_isolated_temp_env


# Authoritative 83-route contract snapshot from main branch baseline (8665e64)
BASELINE_HTTP_ROUTES = {
    ("GET", "/"),
    ("GET", "/api/state"),
    ("POST", "/api/accounts"),
    ("POST", "/api/accounts/bulk"),
    ("POST", "/api/accounts/export-cookies"),
    ("PATCH", "/api/accounts/{account_id}"),
    ("POST", "/api/accounts/check"),
    ("DELETE", "/api/accounts/issues"),
    ("GET", "/api/auth/me"),
    ("POST", "/api/auth/setup-owner"),
    ("POST", "/api/auth/register"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
    ("POST", "/api/auth/redeem"),
    ("GET", "/api/admin/users"),
    ("PATCH", "/api/admin/users/{target_uid}"),
    ("GET", "/api/admin/keys"),
    ("POST", "/api/admin/keys"),
    ("DELETE", "/api/admin/keys/{key_id}"),
    ("POST", "/api/auth/owner-login"),
    ("POST", "/api/auth/owner-logout"),
    ("GET", "/api/admin/games"),
    ("POST", "/api/games"),
    ("PUT", "/api/games/{game_id}"),
    ("PATCH", "/api/games/{game_id}/toggle"),
    ("DELETE", "/api/games/{game_id}"),
    ("POST", "/api/vaults"),
    ("PUT", "/api/vaults/{vault_id}"),
    ("DELETE", "/api/vaults/{vault_id}"),
    ("DELETE", "/api/accounts/{account_id}"),
    ("POST", "/api/accounts/{account_id}/stop"),
    ("POST", "/api/accounts/{account_id}/restart"),
    ("GET", "/api/accounts/{account_id}/logs"),
    ("POST", "/api/scripts"),
    ("PUT", "/api/scripts/{script_id}"),
    ("DELETE", "/api/scripts/{script_id}"),
    ("PUT", "/api/admin/folder-script"),
    ("POST", "/api/profiles"),
    ("PUT", "/api/profiles/{profile_id}"),
    ("DELETE", "/api/profiles/{profile_id}"),
    ("POST", "/api/proxies/bulk"),
    ("POST", "/api/proxies/test"),
    ("POST", "/api/proxies/spread"),
    ("POST", "/api/proxies/{proxy_id}/rotate"),
    ("PATCH", "/api/proxies/{proxy_id}"),
    ("DELETE", "/api/proxies/{proxy_id}"),
    ("DELETE", "/api/proxies"),
    ("POST", "/api/urnetwork/connect"),
    ("DELETE", "/api/urnetwork/disconnect"),
    ("POST", "/api/urnetwork/sync"),
    ("POST", "/api/urnetwork/provision"),
    ("POST", "/api/premium-proxy/config"),
    ("POST", "/api/premium-proxy/test"),
    ("POST", "/api/premium-proxy/topup"),
    ("POST", "/api/premium-proxy/fallback"),
    ("DELETE", "/api/premium-proxy/config"),
    ("POST", "/api/smart-proxy/config"),
    ("POST", "/api/smart-proxy/test"),
    ("DELETE", "/api/smart-proxy/config"),
    ("POST", "/api/smart-proxy/select-region"),
    ("GET", "/api/game-settings"),
    ("PUT", "/api/game-settings"),
    ("POST", "/api/game-settings/reset"),
    ("POST", "/api/fleet/start"),
    ("POST", "/api/fleet/stop"),
    ("POST", "/api/fleet/demo"),
    ("DELETE", "/api/fleet/demo"),
    ("GET", "/api/remote/info"),
    ("POST", "/api/remote/rotate-token"),
    ("GET", "/api/trade/status"),
    ("GET", "/api/trade/quiet-server"),
    ("GET", "/api/trade/resolve-banker"),
    ("POST", "/api/trade/start"),
    ("POST", "/api/trade/stop"),
    ("POST", "/api/remote/push"),
    ("GET", "/api/internal/hot/check"),
    ("GET", "/api/internal/hot/pull"),
    ("POST", "/api/remote/poll"),
    ("GET", "/api/remote/hot/check"),
    ("GET", "/api/remote/hot/pull"),
    ("POST", "/api/system/bench-naath"),
    ("POST", "/api/system/download-rove"),
}

BASELINE_WS_ROUTES = {"/ws"}


class APIContractBaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp, cls._data_dir = create_isolated_temp_env()
        import app as app_mod

        cls.app_mod = app_mod
        cls.app, _ = app_mod.create_app(force_reinit=True)
        cls.client = ASGIAppClient(cls.app)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_01_all_83_routes_registered_with_exact_methods(self) -> None:
        http_pairs: set[tuple[str, str]] = set()
        ws_paths: set[str] = set()

        def _walk(routes_list, prefix: str = "") -> None:
            for r in routes_list:
                if type(r).__name__ == "_IncludedRouter":
                    sub_prefix = getattr(getattr(r, "include_context", None), "prefix", "") or ""
                    _walk(r.original_router.routes, prefix + sub_prefix)
                    continue
                path = prefix + getattr(r, "path", "")
                methods = getattr(r, "methods", None)
                if methods:
                    for m in methods:
                        if m not in ("HEAD", "OPTIONS"):
                            http_pairs.add((m.upper(), path))
                elif type(r).__name__ == "APIWebSocketRoute":
                    ws_paths.add(path)

        _walk(self.app.routes)

        missing_http = BASELINE_HTTP_ROUTES - http_pairs
        missing_ws = BASELINE_WS_ROUTES - ws_paths
        self.assertEqual(missing_http, set(), f"Missing HTTP routes: {sorted(missing_http)}")
        self.assertEqual(missing_ws, set(), f"Missing WS routes: {sorted(missing_ws)}")

    def test_02_index_and_unauthenticated_guards(self) -> None:
        self.client.clear_cookies()
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("NaathFarm", r.text)

        me = self.client.get("/api/auth/me")
        self.assertEqual(me.status_code, 200)
        self.assertTrue(me.json()["needs_setup"])
        self.assertFalse(me.json()["authenticated"])

        self.assertEqual(self.client.get("/api/state").status_code, 401)
        ws_events = self.client.ws_connect_once("/ws")
        self.assertTrue(any(e["type"] == "websocket.close" and e.get("code") == 4401 for e in ws_events))

    def test_03_owner_setup_state_scripts_and_hot_reload(self) -> None:
        self.client.clear_cookies()
        r = self.client.post("/api/auth/setup-owner", {"username": "boss_owner", "password": "Password123!"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["user"]["is_owner"])

        st = self.client.get("/api/state")
        self.assertEqual(st.status_code, 200)
        snap = st.json()
        for key in ("user", "host", "summary", "trackstats", "accounts", "games", "vaults", "scripts", "profiles", "proxies", "smartproxy", "game_settings", "vault_game_settings", "game_settings_defaults", "trade", "events"):
            self.assertIn(key, snap, f"Missing /api/state key: {key}")
        self.assertIsNotNone(snap["host"])
        self.assertGreaterEqual(len(snap["scripts"]), 1)

        # Create game, folder via HTTP API (verifying KI-02 VaultPayload restoration), script, and folder override
        g = self.client.post("/api/games", {"name": "Chop Synthetic", "place_id": 86473586185495, "mode": "universal"})
        self.assertEqual(g.status_code, 200)
        gid = g.json()["id"]

        v_create = self.client.post(
            "/api/vaults",
            {"name": "Test Folder", "game_id": gid, "proxy_mode": "countries", "proxy_countries": ["SG"], "notes": "phase2"},
        )
        self.assertEqual(v_create.status_code, 200, v_create.text)
        vid = v_create.json()["id"]
        v_upd = self.client.put(
            f"/api/vaults/{vid}",
            {"name": "Test Folder Updated", "game_id": gid, "proxy_mode": "countries", "proxy_countries": ["SG", "ID"], "notes": "ok"},
        )
        self.assertEqual(v_upd.status_code, 200, v_upd.text)

        sc = self.client.post("/api/scripts", {"name": "Synthetic Script", "description": "test", "code": "print('[LOG] synthetic')"})
        self.assertEqual(sc.status_code, 200)
        sid = sc.json()["id"]

        assign = self.client.put("/api/admin/folder-script", {"vault_id": vid, "script_id": sid})
        self.assertEqual(assign.status_code, 200)

        tok_hdr = {"X-Ingest-Token": self.app_mod.INGEST_TOKEN}
        hc = self.client.get(f"/api/internal/hot/check?script_id=1&vault_id={vid}", headers=tok_hdr)
        self.assertEqual(hc.status_code, 200)
        self.assertIn("sv", hc.json())
        self.assertIn("gv", hc.json())

        hp = self.client.get(f"/api/internal/hot/pull?script_id=1&vault_id={vid}&want=both", headers=tok_hdr)
        self.assertEqual(hp.status_code, 200)
        self.assertIn("print('[LOG] synthetic')", hp.text)

        # Explicit 0 = No Script (Pure AFK) hot-reload check
        self.assertEqual(self.client.put("/api/admin/folder-script", {"vault_id": vid, "script_id": 0}).status_code, 200)
        hc0 = self.client.get(f"/api/internal/hot/check?script_id=1&vault_id={vid}", headers=tok_hdr)
        self.assertEqual(hc0.json()["sv"], "noscript_0")

        # WebSocket snapshot parity for authenticated owner
        ws_events = self.client.ws_connect_once("/ws")
        text_msgs = [json.loads(e["text"]) for e in ws_events if e["type"] == "websocket.send" and e.get("text")]
        self.assertGreaterEqual(len(text_msgs), 1)
        self.assertIn("trackstats", text_msgs[0])
        self.assertIn("vaults", text_msgs[0])

    def test_04_member_rbac_and_privacy_isolation(self) -> None:
        self.client.clear_cookies()
        # Reject non-Gmail registration
        bad_reg = self.client.post(
            "/api/auth/register",
            {"username": "member_a", "email": "member@yahoo.com", "password": "Password123!"},
        )
        self.assertEqual(bad_reg.status_code, 400)

        ok_reg = self.client.post(
            "/api/auth/register",
            {"username": "member_a", "email": "member.a@gmail.com", "password": "Password123!"},
        )
        self.assertEqual(ok_reg.status_code, 200)
        self.assertFalse(ok_reg.json()["user"]["is_owner"])

        # Login with Gmail works
        self.client.clear_cookies()
        lg = self.client.post("/api/auth/login", {"username": "member.a@gmail.com", "password": "Password123!"})
        self.assertEqual(lg.status_code, 200)

        # Member state privacy: zero scripts, no host telemetry, no profile/vault script_id
        snap = self.client.get("/api/state").json()
        self.assertIsNone(snap["host"])
        self.assertEqual(snap["scripts"], [])
        self.assertEqual(snap["remote_nodes"], [])
        self.assertTrue(all("script_id" not in p for p in snap["profiles"]))
        self.assertTrue(all("script_id" not in v for v in snap["vaults"]))
        # Sensitive owner-only proxy quota/host fields must be stripped for regular members
        for sensitive_key in ("quota_gb", "bytes_used", "cost_per_gb", "display_host", "last_exit_ip"):
            self.assertNotIn(sensitive_key, snap["smartproxy"].get("gateway", {}))
            self.assertNotIn(sensitive_key, snap["smartproxy"].get("premium", {}))

        # Chop a Tree (86473586185495) must be strictly Owner-only: hidden from member state & blocked on APIs
        self.assertTrue(all(int(g.get("place_id") or 0) != 86473586185495 for g in snap["games"]))
        self.assertTrue(all(int(p.get("place_id") or 0) != 86473586185495 for p in snap["profiles"]))
        self.assertNotIn(86473586185495, (snap.get("trade") or {}).get("installed_places") or [])
        for sec in ("features", "options", "tuning"):
            self.assertTrue(
                all(not k.startswith("ct") for k in (snap["game_settings_defaults"].get(sec) or {})),
                f"Member game_settings_defaults.{sec} must not expose ct* keys",
            )
            self.assertTrue(
                all(not k.startswith("ct") for k in (snap["game_settings"].get(sec) or {})),
                f"Member game_settings.{sec} must not expose ct* keys",
            )

        # Owner endpoints & Chop a Tree endpoints strictly return 403 for member
        self.assertEqual(self.client.get("/api/admin/users").status_code, 403)
        self.assertEqual(self.client.get("/api/admin/games").status_code, 403)
        self.assertEqual(self.client.post("/api/scripts", {"name": "x", "code": "print(1)"}).status_code, 403)
        self.assertEqual(self.client.put("/api/admin/folder-script", {"vault_id": 1, "script_id": 1}).status_code, 403)
        self.assertEqual(self.client.get("/api/remote/info").status_code, 403)
        self.assertEqual(self.client.get("/api/trade/quiet-server?place_id=86473586185495").status_code, 403)
        self.assertEqual(
            self.client.post("/api/trade/start", {"place_id": 86473586185495, "external_bankers": ["test"]}).status_code,
            403,
        )
        import db as db_mod
        ct_game = next((g for g in db_mod.list_games(include_disabled=True) if int(g.get("place_id") or 0) == 86473586185495), None)
        if ct_game:
            self.assertEqual(
                self.client.post("/api/vaults", {"name": "BlockedCT", "game_id": ct_game["id"]}).status_code,
                403,
            )
        ct_prof = next((p for p in db_mod.list_profiles() if int(p.get("place_id") or 0) == 86473586185495), None)
        if ct_prof:
            self.assertEqual(
                self.client.post("/api/fleet/start", {"profile_id": ct_prof["id"]}).status_code,
                403,
            )

        # Member can manage own folder, accounts, and game settings

        me_uid = snap["user"]["id"]
        m_vid = db_mod.save_vault("My Member Folder", proxy_mode="smart", user_id=me_uid)

        acc_res = self.client.post(
            "/api/accounts",
            {"label": "mem_acc_1", "cookie": "_|WARNING:-SYNTHETIC-MEMBER-COOKIE-99999", "vault_id": m_vid},
        )
        self.assertEqual(acc_res.status_code, 200)
        aid = acc_res.json()["id"]

        exp = self.client.post("/api/accounts/export-cookies", {"account_ids": [aid], "format": "usn:pw:cookie"})
        self.assertEqual(exp.status_code, 200, exp.text)
        self.assertEqual(exp.json()["count"], 1)
        self.assertIn("mem_acc_1:", exp.json()["text"])
        self.assertIn("SYNTHETIC-MEMBER-COOKIE-99999", exp.json()["text"])

        gs = self.client.get(f"/api/game-settings?vault_id={m_vid}")
        self.assertEqual(gs.status_code, 200)
        gs_body = gs.json()
        gs_body["options"]["summonTier"] = "gold"
        saved_gs = self.client.put(f"/api/game-settings?vault_id={m_vid}", gs_body)
        self.assertEqual(saved_gs.status_code, 200)
        self.assertEqual(saved_gs.json()["options"]["summonTier"], "gold")

    def test_05_folder_and_fleet_start_skips_flagged_accounts(self) -> None:
        """Starting a folder or fleet must skip flagged (status='issue') accounts while allowing explicit per-account retry."""
        import db as db_mod

        self.client.clear_cookies()
        lg = self.client.post("/api/auth/login", {"username": "boss_owner", "password": "Password123!"})
        self.assertEqual(lg.status_code, 200, lg.text)
        snap = self.client.get("/api/state").json()
        prof_id = snap["profiles"][0]["id"]
        owner_uid = snap["user"]["id"]

        vid = db_mod.save_vault("FlagSkipVault", proxy_mode="smart", user_id=owner_uid)
        r_ok = self.client.post(
            "/api/accounts",
            {"label": "healthy_bot", "cookie": "_|WARNING:-SYNTHETIC-HEALTHY-11111", "vault_id": vid},
        )
        r_bad = self.client.post(
            "/api/accounts",
            {"label": "flagged_bot", "cookie": "_|WARNING:-SYNTHETIC-FLAGGED-22222", "vault_id": vid},
        )
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(r_bad.status_code, 200)
        ok_id = r_ok.json()["id"]
        bad_id = r_bad.json()["id"]

        db_mod.set_account_status(bad_id, "issue", "Roblox did not authenticate this account session")

        # 1) Folder Start skips flagged account automatically
        st = self.client.post(
            "/api/fleet/start",
            {"profile_id": prof_id, "vault_id": vid, "dry_run": True, "target": "local"},
        )
        self.assertEqual(st.status_code, 200, st.text)
        body = st.json()
        self.assertEqual(body["queued"], 1)
        self.assertEqual(body["skipped_flagged"], 1)
        self.assertEqual(db_mod.get_account_with_secret(bad_id)["status"], "issue")

        # Stop running demo worker cleanly
        self.client.post("/api/fleet/stop", {})

        # 2) Folder Start when ALL accounts are flagged returns 400 with clear skip notice
        db_mod.set_account_status(ok_id, "issue", "You have been banned from this experience")
        st_all_bad = self.client.post(
            "/api/fleet/start",
            {"profile_id": prof_id, "vault_id": vid, "dry_run": True, "target": "local"},
        )
        self.assertEqual(st_all_bad.status_code, 400)
        self.assertIn("Flagged", st_all_bad.text)

        # 3) Explicit per-account Start (account_ids) still allows manual retry of a specific account
        st_single = self.client.post(
            "/api/fleet/start",
            {"profile_id": prof_id, "account_ids": [bad_id], "dry_run": True, "target": "local"},
        )
        self.assertEqual(st_single.status_code, 200, st_single.text)
        self.assertEqual(st_single.json()["queued"], 1)
        self.assertEqual(st_single.json()["skipped_flagged"], 0)
        self.client.post("/api/fleet/stop", {})

    def test_06_member_trade_sweep_enforces_tab_quota_and_place_access(self) -> None:
        """Non-owner Auto-Trade sweeps must enforce member tab quota and block owner-only farm profiles."""
        from unittest.mock import AsyncMock, patch
        import db as db_mod
        from backend.runtime import get_runtime

        # Register a member with @gmail.com and grant max_tabs=2 via Owner API
        self.client.clear_cookies()
        reg = self.client.post(
            "/api/auth/register",
            {
                "username": "trade_quota_mem",
                "email": "trade.quota@gmail.com",
                "password": "Password123!",
            },
        )
        self.assertEqual(reg.status_code, 200, reg.text)
        me_uid = self.client.get("/api/state").json()["user"]["id"]

        self.client.clear_cookies()
        lg_o = self.client.post("/api/auth/login", {"username": "boss_owner", "password": "Password123!"})
        self.assertEqual(lg_o.status_code, 200, lg_o.text)
        upd = self.client.patch(f"/api/admin/users/{me_uid}", {"max_tabs": 2, "extend_days": 7})
        self.assertEqual(upd.status_code, 200, upd.text)

        ct_prof = next((p for p in db_mod.list_profiles() if int(p.get("place_id") or 0) == 86473586185495), None)
        ct_prof_id = (
            ct_prof["id"]
            if ct_prof
            else db_mod.save_profile({"name": "Owner CT Profile", "place_id": 86473586185495})
        )

        # Log back in as member with max_tabs=2
        self.client.clear_cookies()
        lg_m = self.client.post("/api/auth/login", {"username": "trade_quota_mem", "password": "Password123!"})
        self.assertEqual(lg_m.status_code, 200, lg_m.text)
        vid = db_mod.save_vault("MemTradeVault", proxy_mode="smart", user_id=me_uid)

        a_ids: list[int] = []
        for idx in range(5):
            r = self.client.post(
                "/api/accounts",
                {
                    "label": f"MemTradeUser{idx}",
                    "cookie": f"_|WARNING:-SYNTHETIC-TR-COOKIE-{idx}",
                    "vault_id": vid,
                },
            )
            self.assertEqual(r.status_code, 200, r.text)
            a_ids.append(r.json()["id"])

        rt = get_runtime()
        mock_start = AsyncMock(return_value={"active": True, "status": "starting_receiver"})

        with patch.object(rt.trade_hub, "start_sweep", mock_start):
            # 1) 2/2 tabs already active outside this sweep -> blocked with 403
            db_mod.set_account_status(a_ids[3], "running", "")
            db_mod.set_account_status(a_ids[4], "running", "")
            r_full = self.client.post(
                "/api/trade/start",
                {
                    "receiver_account_ids": [a_ids[0]],
                    "sender_account_ids": [a_ids[1], a_ids[2]],
                    "place_id": 127888232241302,
                    "batch_size": 3,
                    "resume_farming": False,
                },
            )
            self.assertEqual(r_full.status_code, 403)
            mock_start.assert_not_awaited()

            # Reset running statuses
            db_mod.set_account_status(a_ids[3], "stopped", "")
            db_mod.set_account_status(a_ids[4], "stopped", "")

            # 2) Selecting 2 Bankers with max_tabs=2 leaves 0 slots for Senders -> 403
            r_no_slot = self.client.post(
                "/api/trade/start",
                {
                    "receiver_account_ids": [a_ids[0], a_ids[1]],
                    "sender_account_ids": [a_ids[2]],
                    "place_id": 127888232241302,
                    "batch_size": 3,
                    "resume_farming": False,
                },
            )
            self.assertEqual(r_no_slot.status_code, 403)
            mock_start.assert_not_awaited()

            # 3) Passing an Owner-Only farm_profile_id (Chop a Tree) -> 403
            r_ct_prof = self.client.post(
                "/api/trade/start",
                {
                    "receiver_account_ids": [a_ids[0]],
                    "sender_account_ids": [a_ids[1]],
                    "place_id": 127888232241302,
                    "farm_profile_id": ct_prof_id,
                    "batch_size": 1,
                    "resume_farming": True,
                },
            )
            self.assertEqual(r_ct_prof.status_code, 403)
            mock_start.assert_not_awaited()

            # 4) resume_farming=True with max_tabs=2 & 1 Banker -> caps senders & concurrency to 1, never picks CT profile
            r_ok_resume = self.client.post(
                "/api/trade/start",
                {
                    "receiver_account_ids": [a_ids[0]],
                    "sender_account_ids": [a_ids[1], a_ids[2], a_ids[3]],
                    "place_id": 127888232241302,
                    "batch_size": 5,
                    "resume_farming": True,
                },
            )
            self.assertEqual(r_ok_resume.status_code, 200, r_ok_resume.text)
            kw = mock_start.await_args.kwargs
            self.assertEqual(kw["max_total_active_senders"], 1)
            self.assertEqual(kw["batch_size"], 1)
            self.assertEqual(len(kw["sender_account_ids"]), 1)
            self.assertNotEqual(kw["farm_profile_id"], ct_prof_id)

            # 5) resume_farming=False -> keeps all 3 senders queued, but caps concurrent senders to 1
            mock_start.reset_mock()
            r_ok_no_resume = self.client.post(
                "/api/trade/start",
                {
                    "receiver_account_ids": [a_ids[0]],
                    "sender_account_ids": [a_ids[1], a_ids[2], a_ids[3]],
                    "place_id": 127888232241302,
                    "batch_size": 5,
                    "resume_farming": False,
                },
            )
            self.assertEqual(r_ok_no_resume.status_code, 200, r_ok_no_resume.text)
            kw2 = mock_start.await_args.kwargs
            self.assertEqual(kw2["max_total_active_senders"], 1)
            self.assertEqual(kw2["batch_size"], 1)
            self.assertEqual(len(kw2["sender_account_ids"]), 3)

    def test_07_account_import_deduplicates_cookie_fp_per_vault(self) -> None:
        """Single & bulk imports must block duplicate cookies in the same folder while allowing another folder."""
        import db as db_mod

        self.client.clear_cookies()
        lg = self.client.post("/api/auth/login", {"username": "boss_owner", "password": "Password123!"})
        self.assertEqual(lg.status_code, 200, lg.text)
        owner_uid = self.client.get("/api/state").json()["user"]["id"]
        v1 = db_mod.save_vault("DedupeVault1", proxy_mode="smart", user_id=owner_uid)
        v2 = db_mod.save_vault("DedupeVault2", proxy_mode="smart", user_id=owner_uid)

        c1 = "_|WARNING:-SYNTHETIC-DEDUPE-COOKIE-AAA111"
        c2 = "_|WARNING:-SYNTHETIC-DEDUPE-COOKIE-BBB222"

        # 1) Single add succeeds first time, returns 409 Conflict on duplicate in same folder
        r1 = self.client.post("/api/accounts", {"label": "dup_bot_1", "cookie": c1, "vault_id": v1})
        self.assertEqual(r1.status_code, 200, r1.text)
        r_dup = self.client.post("/api/accounts", {"label": "dup_bot_1_again", "cookie": c1, "vault_id": v1})
        self.assertEqual(r_dup.status_code, 409)

        # 2) Same cookie in a DIFFERENT folder (different game) is still allowed
        r_other = self.client.post("/api/accounts", {"label": "dup_bot_1_v2", "cookie": c1, "vault_id": v2})
        self.assertEqual(r_other.status_code, 200, r_other.text)

        # 3) Bulk import skips both already-existing c1 and within-batch duplicate c2 cleanly
        bulk = self.client.post(
            "/api/accounts/bulk",
            {
                "raw_lines": f"dup_a:{c1}\nnew_b:{c2}\nnew_b_copy:{c2}",
                "group_name": "DedupeVault1",
                "vault_id": v1,
            },
        )
        self.assertEqual(bulk.status_code, 200, bulk.text)
        body = bulk.json()
        self.assertEqual(body["added"], 1)
        self.assertEqual(body["skipped_duplicates"], 2)


if __name__ == "__main__":
    unittest.main()
