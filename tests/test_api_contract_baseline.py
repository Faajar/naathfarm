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
        cls.app = app_mod.app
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


if __name__ == "__main__":
    unittest.main()
