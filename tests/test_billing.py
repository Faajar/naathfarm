"""Billing & Personal QRIS Regression Suite: EMVCo CRC-16, mutasi auto-approve, idempotency, and RBAC."""

from __future__ import annotations

import base64
import time
import unittest

from backend.app_factory import create_app
from backend.services import billing_service
from database.repositories import billing as billing_repo
import db
from tests.asgi_client import ASGIAppClient, create_isolated_temp_env


def _make_sample_static_qris(merchant_name: str = "NAATHFARM STORE") -> str:
    """Build a valid synthetic Indonesian static EMVCo QRIS string with real CRC-16."""
    merchant_acct = "0014ID.CO.QRIS.WWW01189360000000000000000208123456780303UMI"
    parts = [
        ("00", "01"),
        ("01", "11"),  # Static QRIS
        ("26", merchant_acct),
        ("52", "5499"),
        ("53", "360"),
        ("58", "ID"),
        ("59", merchant_name),
        ("60", "JAKARTA"),
        ("61", "10110"),
    ]
    body = "".join(f"{t}{len(v):02d}{v}" for t, v in parts) + "6304"
    return body + billing_service.crc16_ccitt_false(body)


class BillingUnitAndIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp, cls._data_dir = create_isolated_temp_env()
        cls.app, cls.rt = create_app(force_reinit=True)
        cls.client = ASGIAppClient(cls.app)

        # Bootstrap Owner & two Members
        cls.client.clear_cookies()
        r = cls.client.post("/api/auth/setup-owner", {"username": "bill_owner", "password": "OwnerPass123!"})
        assert r.status_code == 200, r.text
        cls.owner_cookies = dict(cls.client.cookies)

        cls.client.clear_cookies()
        r1 = cls.client.post(
            "/api/auth/register",
            {"username": "buyer_one", "email": "buyer1@gmail.com", "password": "BuyerPass123!"},
        )
        assert r1.status_code == 200, r1.text
        cls.buyer1_id = int(r1.json()["user"]["id"])
        cls.buyer1_cookies = dict(cls.client.cookies)

        cls.client.clear_cookies()
        r2 = cls.client.post(
            "/api/auth/register",
            {"username": "buyer_two", "email": "buyer2@gmail.com", "password": "BuyerPass123!"},
        )
        assert r2.status_code == 200, r2.text
        cls.buyer2_id = int(r2.json()["user"]["id"])
        cls.buyer2_cookies = dict(cls.client.cookies)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def _as_owner(self) -> None:
        self.client.cookies = dict(self.owner_cookies)

    def _as_buyer1(self) -> None:
        self.client.cookies = dict(self.buyer1_cookies)

    def _as_buyer2(self) -> None:
        self.client.cookies = dict(self.buyer2_cookies)

    def test_01_emvco_dynamic_qris_crc_and_svg(self) -> None:
        static_qris = _make_sample_static_qris("NAATH STORE")
        ok, merchant, err = billing_service.validate_qris_payload(static_qris)
        self.assertTrue(ok, err)
        self.assertEqual(merchant, "NAATH STORE")

        dyn = billing_service.build_dynamic_qris(static_qris, 20147)
        self.assertIn("010212", dyn)
        self.assertIn("540520147", dyn)
        self.assertNotIn("010211", dyn)
        ok_dyn, merchant_dyn, err_dyn = billing_service.validate_qris_payload(dyn)
        self.assertTrue(ok_dyn, err_dyn)
        self.assertEqual(merchant_dyn, "NAATH STORE")

        # Corrupted CRC must fail validation
        bad = dyn[:-1] + ("0" if dyn[-1] != "0" else "1")
        ok_bad, _, _ = billing_service.validate_qris_payload(bad)
        self.assertFalse(ok_bad)

        svg_uri = billing_service.render_qr_svg_data_uri(dyn)
        self.assertTrue(svg_uri.startswith("data:image/svg+xml;base64,"))

    def test_02_indonesian_mutasi_text_parser_and_outgoing_guard(self) -> None:
        self.assertEqual(
            billing_service.extract_idr_amounts_from_text("Pembayaran QRIS sebesar Rp20.147 berhasil diterima"),
            [20147],
        )
        self.assertEqual(
            billing_service.extract_idr_amounts_from_text("Kamu menerima Rp 95.321,00 dari QRIS Dana Bisnis"),
            [95321],
        )
        self.assertEqual(
            billing_service.extract_idr_amounts_from_text("Kredit masuk IDR 1,250,456.00 di rekening"),
            [1250456],
        )
        self.assertTrue(
            billing_service.is_outgoing_mutasi_text("Transfer berhasil ke Budi sebesar Rp 20.147")
        )
        self.assertFalse(
            billing_service.is_outgoing_mutasi_text("Anda menerima pembayaran QRIS sebesar Rp 20.147")
        )

    def test_03_owner_qris_setup_plans_and_image_upload(self) -> None:
        self._as_owner()
        ov = self.client.get("/api/billing/overview")
        self.assertEqual(ov.status_code, 200)
        body = ov.json()
        self.assertGreaterEqual(len(body["plans"]), 4)
        self.assertTrue(body["config"]["webhook_token"].startswith("nfb_"))

        # Reject invalid QRIS string
        bad_cfg = self.client.put(
            "/api/billing/config",
            {"qris_static_payload": "NOT_A_QRIS_STRING", "merchant_name": "NaathFarm"},
        )
        self.assertEqual(bad_cfg.status_code, 400)

        # Save valid static QRIS string
        static_qris = _make_sample_static_qris("NAATHFARM QRIS")
        ok_cfg = self.client.put(
            "/api/billing/config",
            {
                "enabled": True,
                "merchant_name": "NaathFarm",
                "qris_static_payload": static_qris,
                "use_unique_code": True,
                "order_expiry_minutes": 30,
                "custom_calc_enabled": True,
                "custom_rate_per_10_tabs_7d": 20000,
                "custom_normal_per_10_tabs_7d": 25000,
                "custom_min_tabs": 10,
                "custom_max_tabs": 500,
                "custom_step_tabs": 10,
                "custom_30d_discount_pct": 10,
            },
        )
        self.assertEqual(ok_cfg.status_code, 200, ok_cfg.text)
        cfg = ok_cfg.json()["config"]
        self.assertTrue(cfg["qris_ready"])
        self.assertTrue(cfg["has_qris_string"])
        self.assertEqual(cfg["merchant_name"], "NAATHFARM QRIS")

        # Upload minimal valid PNG static QRIS image and verify serving
        tiny_png = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00"
            b"\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        data_url = "data:image/png;base64," + base64.b64encode(tiny_png).decode("ascii")
        up = self.client.post("/api/billing/qris-image", {"data_url": data_url})
        self.assertEqual(up.status_code, 200, up.text)
        self.assertTrue(up.json()["config"]["has_qris_image"])

        img_resp = self.client.get("/api/billing/qris-image")
        self.assertEqual(img_resp.status_code, 200)

        # Owner can create, update, and delete custom catalog plans
        cr = self.client.post(
            "/api/billing/plans",
            {
                "name": "Flash 15 Tab",
                "tabs": 15,
                "duration_days": 7,
                "price_idr": 35000,
                "promo_price_idr": 29000,
                "badge": "FLASH",
                "description": "Promo kilat",
                "sort_order": 99,
                "enabled": True,
            },
        )
        self.assertEqual(cr.status_code, 200, cr.text)
        pid = cr.json()["plan"]["id"]
        self.assertEqual(cr.json()["plan"]["effective_price_idr"], 29000)

        upd = self.client.put(
            f"/api/billing/plans/{pid}",
            {
                "name": "Flash 15 Tab Updated",
                "tabs": 15,
                "duration_days": 7,
                "price_idr": 35000,
                "promo_price_idr": 0,
                "badge": "",
                "description": "Updated",
                "sort_order": 99,
                "enabled": True,
            },
        )
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()["plan"]["effective_price_idr"], 35000)
        self.assertEqual(self.client.delete(f"/api/billing/plans/{pid}").status_code, 200)

    def test_04_checkout_webhook_auto_activation_idempotency_and_rbac(self) -> None:
        # Buyer 1 fetches storefront — must NEVER see owner webhook_token
        self._as_buyer1()
        ov1 = self.client.get("/api/billing/overview")
        self.assertEqual(ov1.status_code, 200)
        self.assertNotIn("webhook_token", ov1.json()["config"])
        starter_plan = ov1.json()["plans"][0]

        # Member must be blocked from all Owner billing endpoints
        self.assertEqual(self.client.put("/api/billing/config", {"merchant_name": "Hack"}).status_code, 403)
        self.assertEqual(self.client.post("/api/billing/webhook/rotate", {}).status_code, 403)

        # Buyer 1 creates Starter 10 Tab (7 Hari) order -> dynamic QRIS + unique 3-digit code
        o1_resp = self.client.post("/api/billing/orders", {"plan_id": starter_plan["id"], "apply_mode": "auto"})
        self.assertEqual(o1_resp.status_code, 200, o1_resp.text)
        o1 = o1_resp.json()["order"]
        self.assertEqual(o1["base_amount"], 20000)
        self.assertGreaterEqual(o1["unique_code"], 101)
        self.assertEqual(o1["total_amount"], 20000 + o1["unique_code"])
        self.assertIn(f"5405{o1['total_amount']}", o1["qris_payload"])
        self.assertTrue(o1["qr_svg_data_uri"].startswith("data:image/svg+xml;base64,"))

        # Buyer 2 creates simultaneous order for SAME plan -> guaranteed unique total_amount & cross-tenant IDOR blocked
        self._as_buyer2()
        self.assertEqual(self.client.get(f"/api/billing/orders/{o1['id']}").status_code, 403)
        self.assertEqual(self.client.post(f"/api/billing/orders/{o1['id']}/cancel", {}).status_code, 403)
        o2_resp = self.client.post("/api/billing/orders", {"plan_id": starter_plan["id"], "apply_mode": "auto"})
        self.assertEqual(o2_resp.status_code, 200)
        o2 = o2_resp.json()["order"]
        self.assertNotEqual(o1["total_amount"], o2["total_amount"])

        # Buyer 1 creates custom calculator order (30 tabs, 30 days -> 3 * 20k * 4 * 0.9 = 216,000)
        self._as_buyer1()
        oc_resp = self.client.post(
            "/api/billing/orders",
            {"custom_tabs": 30, "custom_days": 30, "apply_mode": "add_tabs"},
        )
        self.assertEqual(oc_resp.status_code, 200, oc_resp.text)
        oc = oc_resp.json()["order"]
        self.assertEqual(oc["base_amount"], 216000)
        self.assertEqual(oc["tabs"], 30)
        self.assertEqual(oc["duration_days"], 30)

        # Buyer 1 cannot approve their own order
        self.assertEqual(
            self.client.post(f"/api/billing/orders/{o1['id']}/approve", {"note": "self"}).status_code,
            403,
        )

        # Fetch owner webhook token
        self._as_owner()
        wh_token = self.client.get("/api/billing/overview").json()["config"]["webhook_token"]

        # Webhook with invalid token -> 401
        self.client.clear_cookies()
        bad_wh = self.client.post(
            "/api/billing/webhook/mutasi",
            {"text": f"Pembayaran QRIS sebesar Rp {o1['total_amount']:,}".replace(",", ".")},
            headers={"X-Billing-Webhook-Token": "wrong_token"},
        )
        self.assertEqual(bad_wh.status_code, 401)

        # Outgoing transfer text with same nominal must be ignored!
        out_wh = self.client.post(
            "/api/billing/webhook/mutasi",
            {"text": f"Transfer berhasil ke Toko sebesar Rp {o1['total_amount']:,}".replace(",", ".")},
            headers={"X-Billing-Webhook-Token": wh_token},
        )
        self.assertEqual(out_wh.status_code, 200)
        self.assertFalse(out_wh.json()["matched"])

        # Real incoming QRIS notification -> auto-activates Buyer 1 to 10 tabs / 7 days immediately!
        fmt_amt = f"{o1['total_amount']:,}".replace(",", ".")
        ok_wh = self.client.post(
            "/api/billing/webhook/mutasi",
            {"title": "GoBiz QRIS", "text": f"Anda menerima pembayaran QRIS sebesar Rp {fmt_amt}", "app_name": "GoBiz"},
            headers={"X-Billing-Webhook-Token": wh_token},
        )
        self.assertEqual(ok_wh.status_code, 200, ok_wh.text)
        wh_body = ok_wh.json()
        self.assertTrue(wh_body["matched"])
        self.assertTrue(wh_body["newly_activated"])
        self.assertEqual(wh_body["order"]["status"], "paid")
        self.assertEqual(wh_body["order"]["paid_via"], "webhook_mutasi")

        u1 = db.get_user_by_id(self.buyer1_id)
        self.assertEqual(u1["max_tabs"], 10)
        self.assertGreater(float(u1["expires_at"] or 0), time.time() + 6.9 * 86400)

        # Replay of exact same webhook must NOT double-credit Buyer 1!
        replay_wh = self.client.post(
            "/api/billing/webhook/mutasi",
            {"text": f"Anda menerima pembayaran QRIS sebesar Rp {fmt_amt}"},
            headers={"X-Billing-Webhook-Token": wh_token},
        )
        self.assertEqual(replay_wh.status_code, 200)
        self.assertFalse(replay_wh.json()["matched"])
        self.assertEqual(db.get_user_by_id(self.buyer1_id)["max_tabs"], 10)

        # Buyer 1 confirms custom order (add_tabs: +30 tabs) -> Owner 1-click approve -> now 40 tabs total!
        self._as_buyer1()
        conf = self.client.post(
            f"/api/billing/orders/{oc['id']}/confirm",
            {"payer_name": "Budi", "payer_note": "Dana"},
        )
        self.assertEqual(conf.status_code, 200)
        self.assertEqual(conf.json()["order"]["status"], "awaiting_confirm")

        self._as_owner()
        app1 = self.client.post(f"/api/billing/orders/{oc['id']}/approve", {"note": "Cek mutasi OK"})
        self.assertEqual(app1.status_code, 200, app1.text)
        self.assertTrue(app1.json()["newly_activated"])
        self.assertEqual(app1.json()["quota"]["max_tabs"], 40)

        # Calling approve a 2nd time is strictly idempotent (zero double-credit)
        app2 = self.client.post(f"/api/billing/orders/{oc['id']}/approve", {"note": "Double click"})
        self.assertEqual(app2.status_code, 200)
        self.assertFalse(app2.json()["newly_activated"])
        self.assertEqual(db.get_user_by_id(self.buyer1_id)["max_tabs"], 40)

        # Direct repository check: revenue summary counts both paid orders
        rev = billing_repo.get_billing_revenue_summary()
        self.assertEqual(rev["paid_count"], 2)
        self.assertEqual(rev["total_revenue_idr"], o1["total_amount"] + oc["total_amount"])

    def test_05_balance_topup_min_20k_pay_with_balance_and_ledger(self) -> None:
        self._as_buyer2()
        # Strictly reject top-up amounts under Rp 20.000
        for bad_amt in (0, 5000, 19999):
            r_bad = self.client.post("/api/billing/topup", {"amount_idr": bad_amt})
            self.assertIn(r_bad.status_code, (400, 422), f"Expected rejection for {bad_amt}, got {r_bad.status_code}")

        # Custom top-up Rp 55.000 via QRIS succeeds with dynamic QRIS & unique code
        tu_resp = self.client.post("/api/billing/topup", {"amount_idr": 55000})
        self.assertEqual(tu_resp.status_code, 200, tu_resp.text)
        tu = tu_resp.json()["order"]
        self.assertEqual(tu["order_kind"], "topup")
        self.assertEqual(tu["base_amount"], 55000)
        self.assertGreaterEqual(tu["unique_code"], 101)
        self.assertEqual(tu["total_amount"], 55000 + tu["unique_code"])
        self.assertIn(f"5405{tu['total_amount']}", tu["qris_payload"])

        # Auto-credit balance via mutasi webhook (and verify replay does NOT double-credit)
        self._as_owner()
        wh_token = self.client.get("/api/billing/overview").json()["config"]["webhook_token"]
        rev_before = billing_repo.get_billing_revenue_summary()["total_revenue_idr"]
        fmt_amt = f"{tu['total_amount']:,}".replace(",", ".")

        self.client.clear_cookies()
        wh = self.client.post(
            "/api/billing/webhook/mutasi",
            {"text": f"Dana Bisnis: Kamu menerima Rp {fmt_amt} via QRIS"},
            headers={"X-Billing-Webhook-Token": wh_token},
        )
        self.assertEqual(wh.status_code, 200, wh.text)
        self.assertTrue(wh.json()["matched"])
        self.assertEqual(wh.json()["quota"]["balance_idr"], 55000)
        self.assertEqual(db.get_user_by_id(self.buyer2_id)["balance_idr"], 55000)

        # Replay webhook must be ignored
        wh_dup = self.client.post(
            "/api/billing/webhook/mutasi",
            {"text": f"Dana Bisnis: Kamu menerima Rp {fmt_amt} via QRIS"},
            headers={"X-Billing-Webhook-Token": wh_token},
        )
        self.assertFalse(wh_dup.json()["matched"])
        self.assertEqual(db.get_user_by_id(self.buyer2_id)["balance_idr"], 55000)

        # Buyer 2 pays for Starter 10 Tab (Rp 20.000) directly from Balance -> instant activation!
        self._as_buyer2()
        ov = self.client.get("/api/billing/overview").json()
        self.assertEqual(ov["user"]["balance_idr"], 55000)
        starter = ov["plans"][0]
        scale = [p for p in ov["plans"] if p["tabs"] == 50][0]

        pay_ok = self.client.post(
            "/api/billing/orders/pay-balance",
            {"plan_id": starter["id"], "apply_mode": "auto"},
        )
        self.assertEqual(pay_ok.status_code, 200, pay_ok.text)
        self.assertEqual(pay_ok.json()["quota"]["balance_idr"], 35000)
        self.assertEqual(pay_ok.json()["quota"]["max_tabs"], 10)
        self.assertEqual(pay_ok.json()["order"]["provider"], "balance")

        # Insufficient balance for Rp 95.000 Scale plan -> 400 and balance unchanged
        pay_low = self.client.post(
            "/api/billing/orders/pay-balance",
            {"plan_id": scale["id"], "apply_mode": "auto"},
        )
        self.assertEqual(pay_low.status_code, 400)
        self.assertEqual(db.get_user_by_id(self.buyer2_id)["balance_idr"], 35000)

        # Member cannot adjust their own balance (403)
        self.assertEqual(
            self.client.post(f"/api/billing/users/{self.buyer2_id}/balance", {"delta_idr": 100000}).status_code,
            403,
        )

        # Owner can adjust member balance (+10k -> 45k), and negative over-deduction is blocked (400)
        self._as_owner()
        adj = self.client.post(
            f"/api/billing/users/{self.buyer2_id}/balance",
            {"delta_idr": 10000, "note": "Bonus awal"},
        )
        self.assertEqual(adj.status_code, 200, adj.text)
        self.assertEqual(adj.json()["balance_idr"], 45000)
        self.assertEqual(
            self.client.post(f"/api/billing/users/{self.buyer2_id}/balance", {"delta_idr": -999999}).status_code,
            400,
        )

        # Ledger has 3 entries (+55000 topup, -20000 purchase, +10000 owner adjust)
        ledger = billing_repo.list_balance_ledger(user_id=self.buyer2_id)
        self.assertEqual([e["delta_idr"] for e in ledger], [10000, -20000, 55000])

        # Revenue accounting does NOT double-count balance spend as extra cash inflow
        rev_after = billing_repo.get_billing_revenue_summary()
        self.assertEqual(rev_after["total_revenue_idr"], rev_before + tu["total_amount"])
        self.assertEqual(rev_after["balance_spent_idr"], 20000)
        self.assertEqual(rev_after["total_user_balance_idr"], 45000)


if __name__ == "__main__":
    unittest.main()
