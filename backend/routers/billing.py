"""Billing, flexible tab plans, QRIS dynamic checkout, and mutasi auto-activation routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from backend.dependencies import require_owner, require_user
from backend.runtime import get_runtime
from backend.schemas.billing import (
    BillingAdminDecisionPayload,
    BillingBalanceAdjustPayload,
    BillingConfigPayload,
    BillingMutasiWebhookPayload,
    BillingOrderConfirmPayload,
    BillingOrderCreatePayload,
    BillingPlanPayload,
    BillingQrisImageUploadPayload,
    BillingTopupCreatePayload,
)
from backend.services import billing_service
from backend.services.auth_service import public_user
from database.repositories import billing as billing_repo

router = APIRouter(prefix="/api/billing", tags=["billing"])


@router.get("/overview")
async def get_billing_overview_api(request: Request, status: str | None = None) -> dict[str, Any]:
    user = require_user(request)
    is_owner = bool(user.get("is_owner"))
    cfg = billing_service.get_billing_public_config(include_owner_secrets=is_owner)
    plans = billing_repo.list_billing_plans(include_disabled=is_owner)
    if is_owner:
        raw_orders = billing_repo.list_billing_orders(status=status, limit=120)
        summary = billing_repo.get_billing_revenue_summary()
        ledger = billing_repo.list_balance_ledger(user_id=None, limit=60)
    else:
        raw_orders = billing_repo.list_billing_orders(user_id=int(user["id"]), status=status, limit=50)
        summary = None
        ledger = billing_repo.list_balance_ledger(user_id=int(user["id"]), limit=40)

    # Only embed inline SVG QR for the user's newest active pending order to keep overview snappy
    orders: list[dict[str, Any]] = []
    svg_embedded = False
    for o in raw_orders:
        want_svg = (
            not svg_embedded
            and o["status"] in ("pending", "awaiting_confirm")
            and int(o["user_id"]) == int(user["id"])
        )
        if want_svg:
            svg_embedded = True
        orders.append(billing_service.enrich_order_for_client(o, include_qr_svg=want_svg))

    return {
        "config": cfg,
        "plans": plans,
        "orders": orders,
        "ledger": ledger,
        "summary": summary,
        "user": public_user(user),
    }


@router.get("/qris-image")
async def get_billing_qris_image_api(request: Request) -> FileResponse:
    require_user(request)
    img_path = billing_service.get_qris_image_path()
    if not img_path:
        raise HTTPException(status_code=404, detail="Gambar QRIS statis belum diupload.")
    media_map = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}
    return FileResponse(
        path=img_path,
        media_type=media_map.get(img_path.suffix.lower(), "application/octet-stream"),
        headers={"Cache-Control": "no-store"},
    )


@router.post("/orders")
async def create_billing_order_api(payload: BillingOrderCreatePayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    order = billing_service.create_member_order(user, payload)
    rt.fleet.push_event(
        "info",
        f"[Billing] Order baru {order['order_code']} oleh {order['username'] or user['username']} "
        f"({order['plan_name']} · Rp {order['total_amount']:,}).",
    )
    return {"ok": True, "order": order}


@router.post("/topup")
async def create_balance_topup_api(payload: BillingTopupCreatePayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    order = billing_service.create_balance_topup_order(user, payload.amount_idr)
    rt.fleet.push_event(
        "info",
        f"[Billing] Top-Up Saldo {order['order_code']} oleh {order['username'] or user['username']} "
        f"(Saldo Rp {order['base_amount']:,} · Total QRIS Rp {order['total_amount']:,}).",
    )
    return {"ok": True, "order": order}


@router.post("/orders/pay-balance")
async def pay_order_with_balance_api(
    payload: BillingOrderCreatePayload, request: Request
) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    order, quota = billing_service.purchase_plan_with_balance(user, payload)
    rt.fleet.push_event(
        "success",
        f"[Billing] {order['username'] or user['username']} beli {order['plan_name']} pakai Saldo "
        f"(Rp {order['total_amount']:,}) -> {quota['max_tabs']} tabs aktif (sisa saldo Rp {quota['balance_idr']:,}).",
    )
    return {"ok": True, "order": order, "quota": quota}


@router.post("/users/{target_uid}/balance")
async def adjust_user_balance_api(
    target_uid: int, payload: BillingBalanceAdjustPayload, request: Request
) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    try:
        res = billing_repo.adjust_user_balance(target_uid, payload.delta_idr, note=payload.note)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    sign = "+" if res["delta_idr"] > 0 else ""
    rt.fleet.push_event(
        "info",
        f"[Owner] Saldo {res['username']} disesuaikan {sign}Rp {res['delta_idr']:,} -> Rp {res['balance_idr']:,}.",
    )
    return {"ok": True, **res}


@router.get("/orders/{order_id}")
async def get_billing_order_api(order_id: int, request: Request) -> dict[str, Any]:
    user = require_user(request)
    order = billing_repo.get_billing_order(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order tidak ditemukan.")
    if not user.get("is_owner") and int(order["user_id"]) != int(user["id"]):
        raise HTTPException(status_code=403, detail="Akses order ditolak.")
    return {"order": billing_service.enrich_order_for_client(order, include_qr_svg=True)}


@router.post("/orders/{order_id}/confirm")
async def confirm_billing_order_api(
    order_id: int, payload: BillingOrderConfirmPayload, request: Request
) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    try:
        order = billing_repo.mark_order_awaiting_confirm(
            order_id,
            int(user["id"]),
            payer_name=payload.payer_name,
            payer_note=payload.payer_note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    rt.fleet.push_event(
        "info",
        f"[Billing] Konfirmasi bayar dari {order['username'] or user['username']} untuk {order['order_code']} "
        f"(Rp {order['total_amount']:,}).",
    )
    return {"ok": True, "order": billing_service.enrich_order_for_client(order, include_qr_svg=True)}


@router.post("/orders/{order_id}/cancel")
async def cancel_billing_order_api(order_id: int, request: Request) -> dict[str, Any]:
    user = require_user(request)
    order = billing_repo.get_billing_order(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order tidak ditemukan.")
    if not user.get("is_owner") and int(order["user_id"]) != int(user["id"]):
        raise HTTPException(status_code=403, detail="Akses order ditolak.")
    try:
        updated = billing_repo.cancel_or_reject_order(
            order_id,
            new_status="cancelled",
            user_id=None if user.get("is_owner") else int(user["id"]),
            note="Dibatalkan oleh pengguna",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True, "order": updated}


@router.put("/config")
async def save_billing_config_api(payload: BillingConfigPayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    cfg = billing_service.save_billing_config(payload)
    rt.fleet.push_event("success", f"[Owner] Pengaturan QRIS & Billing diperbarui ({cfg['merchant_name']}).")
    return {"ok": True, "config": cfg}


@router.post("/qris-image")
async def upload_billing_qris_image_api(
    payload: BillingQrisImageUploadPayload, request: Request
) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    cfg = billing_service.save_qris_image_data_url(payload.data_url)
    rt.fleet.push_event("success", "[Owner] Gambar QRIS statis berhasil diupload.")
    return {"ok": True, "config": cfg}


@router.delete("/qris-image")
async def delete_billing_qris_image_api(request: Request) -> dict[str, Any]:
    require_owner(request)
    cfg = billing_service.delete_qris_image()
    return {"ok": True, "config": cfg}


@router.post("/webhook/rotate")
async def rotate_billing_webhook_token_api(request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    cfg = billing_service.rotate_billing_webhook_token()
    rt.fleet.push_event("info", "[Owner] Token Webhook Mutasi Billing dirotasi.")
    return {"ok": True, "config": cfg}


@router.post("/plans")
async def create_billing_plan_api(payload: BillingPlanPayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    plan = billing_repo.save_billing_plan(
        name=payload.name,
        tabs=payload.tabs,
        duration_days=payload.duration_days,
        price_idr=payload.price_idr,
        promo_price_idr=payload.promo_price_idr,
        badge=payload.badge,
        description=payload.description,
        sort_order=payload.sort_order,
        enabled=payload.enabled,
    )
    rt.fleet.push_event("success", f"[Owner] Paket billing '{plan['name']}' ditambahkan.")
    return {"ok": True, "plan": plan}


@router.put("/plans/{plan_id}")
async def update_billing_plan_api(
    plan_id: int, payload: BillingPlanPayload, request: Request
) -> dict[str, Any]:
    require_owner(request)
    try:
        plan = billing_repo.save_billing_plan(
            plan_id=plan_id,
            name=payload.name,
            tabs=payload.tabs,
            duration_days=payload.duration_days,
            price_idr=payload.price_idr,
            promo_price_idr=payload.promo_price_idr,
            badge=payload.badge,
            description=payload.description,
            sort_order=payload.sort_order,
            enabled=payload.enabled,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"ok": True, "plan": plan}


@router.delete("/plans/{plan_id}")
async def delete_billing_plan_api(plan_id: int, request: Request) -> dict[str, Any]:
    require_owner(request)
    if not billing_repo.delete_billing_plan(plan_id):
        raise HTTPException(status_code=404, detail="Paket tidak ditemukan.")
    return {"ok": True}


@router.post("/orders/{order_id}/approve")
async def approve_billing_order_api(
    order_id: int, payload: BillingAdminDecisionPayload, request: Request
) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    try:
        order, quota, newly_activated = billing_repo.activate_paid_order(
            order_id,
            paid_via="owner_manual",
            verified_note=payload.note or "Disetujui manual oleh Owner",
            allow_expired_manual=bool(payload.allow_expired),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if newly_activated:
        if order.get("order_kind") == "topup":
            msg = (
                f"[Owner] Top-Up {order['order_code']} ({order['username']}) disetujui -> "
                f"+Rp {quota.get('added_balance_idr', 0):,} (Saldo: Rp {quota.get('balance_idr', 0):,})."
            )
        else:
            msg = f"[Owner] Order {order['order_code']} ({order['username']}) disetujui -> {quota['max_tabs']} tabs aktif!"
        rt.fleet.push_event("success", msg)
    return {"ok": True, "newly_activated": newly_activated, "order": order, "quota": quota}


@router.post("/orders/{order_id}/reject")
async def reject_billing_order_api(
    order_id: int, payload: BillingAdminDecisionPayload, request: Request
) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    try:
        order = billing_repo.cancel_or_reject_order(
            order_id,
            new_status="rejected",
            user_id=None,
            note=payload.note or "Ditolak oleh Owner",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    rt.fleet.push_event("warn", f"[Owner] Order {order['order_code']} ({order['username']}) ditolak.")
    return {"ok": True, "order": order}


@router.post("/topup")
async def create_balance_topup_api(payload: BillingTopupCreatePayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    order = billing_service.create_balance_topup_order(user, payload.amount_idr)
    rt.fleet.push_event(
        "info",
        f"[Billing] Top-Up Saldo {order['order_code']} oleh {order['username'] or user['username']} "
        f"(Saldo Rp {order['base_amount']:,} · Total QRIS Rp {order['total_amount']:,}).",
    )
    return {"ok": True, "order": order}


@router.post("/orders/pay-balance")
async def pay_order_with_balance_api(
    payload: BillingOrderCreatePayload, request: Request
) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    order, quota = billing_service.purchase_plan_with_balance(user, payload)
    rt.fleet.push_event(
        "success",
        f"[Billing] {order['username'] or user['username']} beli {order['plan_name']} pakai Saldo "
        f"(Rp {order['total_amount']:,}) -> {quota['max_tabs']} tabs aktif (sisa saldo Rp {quota['balance_idr']:,}).",
    )
    return {"ok": True, "order": order, "quota": quota}


@router.post("/users/{target_uid}/balance")
async def adjust_user_balance_api(
    target_uid: int, payload: BillingBalanceAdjustPayload, request: Request
) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    try:
        res = billing_repo.adjust_user_balance(target_uid, payload.delta_idr, note=payload.note)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    sign = "+" if res["delta_idr"] > 0 else ""
    rt.fleet.push_event(
        "info",
        f"[Owner] Saldo {res['username']} disesuaikan {sign}Rp {res['delta_idr']:,} -> Rp {res['balance_idr']:,}.",
    )
    return {"ok": True, **res}


@router.post("/webhook/mutasi")
async def billing_mutasi_webhook_api(
    payload: BillingMutasiWebhookPayload, request: Request
) -> dict[str, Any]:
    """Secret-token authenticated webhook for MacroDroid / Tasker / GoBiz / Bank notification auto-approve."""
    provided = (request.headers.get("X-Billing-Webhook-Token") or payload.token or "").strip()
    if not billing_service.verify_webhook_token(provided):
        raise HTTPException(status_code=401, detail="Invalid billing webhook token.")
    return billing_service.process_mutasi_webhook(
        amount=payload.amount,
        text=payload.text,
        title=payload.title,
        app_name=payload.app_name,
        direction=payload.direction,
        external_ref=payload.external_ref,
    )
