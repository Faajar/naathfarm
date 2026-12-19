"""QRIS EMVCo dynamic generator, custom tab pricing, mutasi parser, and atomic billing workflow."""

from __future__ import annotations

import base64
import hmac
import io
import json
import re
import secrets
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from backend.runtime import get_runtime
from backend.schemas.billing import BillingConfigPayload, BillingOrderCreatePayload
import config
from database.repositories import billing as billing_repo
import db

BILLING_PROVIDER_KEY = "billing_config"
DEFAULT_INSTRUCTIONS = (
    "Scan QRIS pakai GoPay / Dana / OVO / ShopeePay / Mobile Banking. "
    "Pastikan nominal persis sampai 3 digit kode unik agar paket langsung aktif otomatis!"
)

DEFAULT_BILLING_META: dict[str, Any] = {
    "enabled": True,
    "merchant_name": "NaathFarm",
    "instructions": DEFAULT_INSTRUCTIONS,
    "contact_note": "",
    "use_unique_code": True,
    "order_expiry_minutes": 30,
    "qris_image_ext": "",
    "custom_calc_enabled": True,
    "custom_rate_per_10_tabs_7d": 20000,
    "custom_normal_per_10_tabs_7d": 25000,
    "custom_min_tabs": 10,
    "custom_max_tabs": 500,
    "custom_step_tabs": 10,
    "custom_30d_discount_pct": 10,
    "min_topup_idr": 20000,
}

MIN_TOPUP_IDR = 20000

OUTGOING_MUTASI_MARKERS = (
    "transfer berhasil ke",
    "berhasil transfer ke",
    "pembayaran ke ",
    "bayar tagihan",
    "tarik tunai",
    "kirim uang ke",
    "dana keluar",
    "transaksi keluar",
    "mutasi debit",
    "pengeluaran",
)


def crc16_ccitt_false(payload: str) -> str:
    """Compute standard EMVCo / QRIS CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF)."""
    crc = 0xFFFF
    for byte in payload.encode("utf-8"):
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def parse_emv_tlv(payload: str) -> list[tuple[str, str]]:
    """Parse top-level EMVCo TLV fields `(tag, value)` from a QRIS payload string."""
    s = (payload or "").strip()
    items: list[tuple[str, str]] = []
    idx = 0
    n = len(s)
    while idx < n:
        if idx + 4 > n:
            raise ValueError("Payload QRIS terpotong (header TLV kurang dari 4 karakter).")
        tag = s[idx : idx + 2]
        len_str = s[idx + 2 : idx + 4]
        if not len_str.isdigit():
            raise ValueError(f"Panjang TLV tidak valid pada tag '{tag}'.")
        length = int(len_str)
        val_start = idx + 4
        val_end = val_start + length
        if val_end > n:
            raise ValueError(f"Nilai TLV terpotong pada tag '{tag}'.")
        items.append((tag, s[val_start:val_end]))
        idx = val_end
    return items


def _clean_qris_str(raw: str) -> str:
    return (raw or "").strip().replace("\r", "").replace("\n", "")


def validate_qris_payload(raw_payload: str) -> tuple[bool, str, str]:
    """Validate an Indonesian EMVCo QRIS string.

    Returns `(is_valid, merchant_name, error_message)`.
    """
    s = _clean_qris_str(raw_payload)
    if not s:
        return False, "", "String QRIS kosong."
    if not s.startswith("000201"):
        return False, "", "String QRIS harus diawali '000201' (format standar EMVCo QRIS)."
    try:
        fields = parse_emv_tlv(s)
    except ValueError as exc:
        return False, "", str(exc)

    tags = {t: v for t, v in fields}
    has_merchant_info = any(t.isdigit() and 26 <= int(t) <= 51 for t in tags)
    if not has_merchant_info:
        return False, "", "Data merchant QRIS (tag 26–51) tidak ditemukan."
    if "63" in tags:
        crc_idx = s.rfind("6304")
        if crc_idx >= 0 and len(s) == crc_idx + 8:
            expected = crc16_ccitt_false(s[: crc_idx + 4])
            actual = s[crc_idx + 4 :].upper()
            if actual != expected:
                return False, "", f"Checksum CRC-16 QRIS tidak cocok (got {actual}, expected {expected}). Pastikan copy utuh."
    merchant_name = (tags.get("59") or "").strip()
    return True, merchant_name, ""


def build_dynamic_qris(static_payload: str, amount_idr: int) -> str:
    """Convert any valid static EMVCo QRIS payload into a dynamic nominal QRIS with valid CRC-16."""
    s = _clean_qris_str(static_payload)
    ok, _, err = validate_qris_payload(s)
    if not ok:
        raise ValueError(err or "String QRIS tidak valid.")

    amt_str = str(max(1, int(amount_idr)))
    fields = parse_emv_tlv(s)
    rebuilt: list[tuple[str, str]] = []
    inserted_amount = False
    has_poi = False

    for tag, val in fields:
        if tag in ("54", "63"):
            continue
        if tag == "01":
            rebuilt.append(("01", "12"))  # 12 = Dynamic QRIS
            has_poi = True
            continue
        if tag == "58" and not inserted_amount:
            rebuilt.append(("54", amt_str))
            inserted_amount = True
        rebuilt.append((tag, val))

    if not has_poi:
        # Insert Point of Initiation right after Payload Format Indicator (00)
        insert_at = 1 if rebuilt and rebuilt[0][0] == "00" else 0
        rebuilt.insert(insert_at, ("01", "12"))
    if not inserted_amount:
        rebuilt.append(("54", amt_str))

    body = "".join(f"{t}{len(v):02d}{v}" for t, v in rebuilt) + "6304"
    return body + crc16_ccitt_false(body)


def render_qr_svg_data_uri(payload: str) -> str:
    """Encode a QRIS payload into an inline SVG data URI using `segno`."""
    if not (payload or "").strip():
        return ""
    try:
        import segno
    except ImportError:
        return ""
    qr = segno.make(payload.strip(), error="m")
    buf = io.BytesIO()
    qr.save(buf, kind="svg", scale=6, border=2, dark="#0f172a", light="#ffffff", xmldecl=False)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


def _read_billing_secret_bundle() -> tuple[dict[str, Any], dict[str, Any]]:
    rt = get_runtime()
    row = db.get_provider_config(BILLING_PROVIDER_KEY)
    meta = {**DEFAULT_BILLING_META, **((row or {}).get("meta") or {})}
    secret_data: dict[str, Any] = {"qris_static_payload": "", "webhook_token": ""}
    enc = (row or {}).get("encrypted_secret") or ""
    if enc:
        try:
            raw = rt.vault.decrypt(enc)
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                secret_data["qris_static_payload"] = str(parsed.get("qris_static_payload") or "")
                secret_data["webhook_token"] = str(parsed.get("webhook_token") or "")
        except Exception:
            pass
    if not secret_data["webhook_token"]:
        secret_data["webhook_token"] = f"nfb_{secrets.token_urlsafe(24)}"
        db.save_provider_config(
            BILLING_PROVIDER_KEY,
            rt.vault.encrypt(json.dumps(secret_data)),
            meta,
        )
    return meta, secret_data


def get_qris_image_path(meta: dict[str, Any] | None = None) -> Path | None:
    if meta is None:
        meta, _ = _read_billing_secret_bundle()
    ext = str(meta.get("qris_image_ext") or "").strip().lower()
    if ext not in ("png", "jpg", "webp"):
        return None
    candidate = config.DATA_DIR / f"billing_qris.{ext}"
    return candidate if candidate.is_file() else None


def get_billing_public_config(*, include_owner_secrets: bool = False) -> dict[str, Any]:
    meta, sec = _read_billing_secret_bundle()
    has_qris_string = bool((sec.get("qris_static_payload") or "").strip())
    img_path = get_qris_image_path(meta)
    has_qris_image = img_path is not None
    qris_ready = has_qris_string or has_qris_image
    out: dict[str, Any] = {
        "enabled": bool(meta.get("enabled", True)),
        "qris_ready": qris_ready,
        "has_qris_string": has_qris_string,
        "has_qris_image": has_qris_image,
        "qris_image_url": f"/api/billing/qris-image?v={int(img_path.stat().st_mtime)}" if img_path else "",
        "merchant_name": str(meta.get("merchant_name") or "NaathFarm"),
        "instructions": str(meta.get("instructions") or DEFAULT_INSTRUCTIONS),
        "contact_note": str(meta.get("contact_note") or ""),
        "use_unique_code": bool(meta.get("use_unique_code", True)),
        "order_expiry_minutes": int(meta.get("order_expiry_minutes") or 30),
        "custom_calc_enabled": bool(meta.get("custom_calc_enabled", True)),
        "custom_rate_per_10_tabs_7d": int(meta.get("custom_rate_per_10_tabs_7d") or 20000),
        "custom_normal_per_10_tabs_7d": int(meta.get("custom_normal_per_10_tabs_7d") or 25000),
        "custom_min_tabs": int(meta.get("custom_min_tabs") or 10),
        "custom_max_tabs": int(meta.get("custom_max_tabs") or 500),
        "custom_step_tabs": int(meta.get("custom_step_tabs") or 10),
        "custom_30d_discount_pct": int(meta.get("custom_30d_discount_pct") or 10),
        "min_topup_idr": max(MIN_TOPUP_IDR, int(meta.get("min_topup_idr") or MIN_TOPUP_IDR)),
    }
    if include_owner_secrets:
        out["webhook_token"] = str(sec.get("webhook_token") or "")
        qstr = str(sec.get("qris_static_payload") or "")
        out["qris_preview_mask"] = f"{qstr[:18]}…{qstr[-10:]}" if len(qstr) > 32 else qstr
    return out


def save_billing_config(payload: BillingConfigPayload) -> dict[str, Any]:
    rt = get_runtime()
    meta, sec = _read_billing_secret_bundle()
    merchant_name = payload.merchant_name.strip() or meta.get("merchant_name") or "NaathFarm"

    if payload.clear_qris_payload:
        sec["qris_static_payload"] = ""
    elif payload.qris_static_payload.strip():
        clean_qris = _clean_qris_str(payload.qris_static_payload)
        ok, extracted_merchant, err = validate_qris_payload(clean_qris)
        if not ok:
            raise HTTPException(status_code=400, detail=f"String QRIS tidak valid: {err}")
        sec["qris_static_payload"] = clean_qris
        if extracted_merchant and (not payload.merchant_name.strip() or payload.merchant_name.strip() == "NaathFarm"):
            merchant_name = extracted_merchant

    min_tabs = max(1, int(payload.custom_min_tabs))
    max_tabs = max(min_tabs, int(payload.custom_max_tabs))
    step_tabs = max(1, min(max_tabs, int(payload.custom_step_tabs)))

    new_meta = {
        **meta,
        "enabled": bool(payload.enabled),
        "merchant_name": merchant_name[:64],
        "instructions": payload.instructions.strip() or DEFAULT_INSTRUCTIONS,
        "contact_note": payload.contact_note.strip()[:160],
        "use_unique_code": bool(payload.use_unique_code),
        "order_expiry_minutes": int(payload.order_expiry_minutes),
        "custom_calc_enabled": bool(payload.custom_calc_enabled),
        "custom_rate_per_10_tabs_7d": int(payload.custom_rate_per_10_tabs_7d),
        "custom_normal_per_10_tabs_7d": max(
            int(payload.custom_rate_per_10_tabs_7d),
            int(payload.custom_normal_per_10_tabs_7d),
        ),
        "custom_min_tabs": min_tabs,
        "custom_max_tabs": max_tabs,
        "custom_step_tabs": step_tabs,
        "custom_30d_discount_pct": int(payload.custom_30d_discount_pct),
        "min_topup_idr": max(MIN_TOPUP_IDR, int(payload.min_topup_idr or MIN_TOPUP_IDR)),
    }
    db.save_provider_config(
        BILLING_PROVIDER_KEY,
        rt.vault.encrypt(json.dumps(sec)),
        new_meta,
    )
    return get_billing_public_config(include_owner_secrets=True)


def rotate_billing_webhook_token() -> dict[str, Any]:
    rt = get_runtime()
    meta, sec = _read_billing_secret_bundle()
    sec["webhook_token"] = f"nfb_{secrets.token_urlsafe(24)}"
    db.save_provider_config(
        BILLING_PROVIDER_KEY,
        rt.vault.encrypt(json.dumps(sec)),
        meta,
    )
    return get_billing_public_config(include_owner_secrets=True)


def save_qris_image_data_url(data_url: str) -> dict[str, Any]:
    """Validate and save an uploaded static QRIS image (PNG/JPEG/WEBP, <= 2 MB)."""
    raw_in = (data_url or "").strip()
    if "," in raw_in and raw_in.lower().startswith("data:"):
        _, b64_part = raw_in.split(",", 1)
    else:
        b64_part = raw_in
    try:
        blob = base64.b64decode(b64_part, validate=True)
    except Exception:
        raise HTTPException(status_code=400, detail="Format gambar QRIS base64 tidak valid.")
    if len(blob) < 32 or len(blob) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Ukuran gambar QRIS harus di bawah 2 MB.")

    if blob.startswith(b"\x89PNG\r\n\x1a\n"):
        ext = "png"
    elif blob.startswith(b"\xff\xd8\xff"):
        ext = "jpg"
    elif len(blob) >= 12 and blob[:4] == b"RIFF" and blob[8:12] == b"WEBP":
        ext = "webp"
    else:
        raise HTTPException(status_code=400, detail="Hanya mendukung gambar PNG, JPG, atau WEBP.")

    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    for old_ext in ("png", "jpg", "webp"):
        old_p = config.DATA_DIR / f"billing_qris.{old_ext}"
        if old_p.exists():
            old_p.unlink(missing_ok=True)

    target = config.DATA_DIR / f"billing_qris.{ext}"
    target.write_bytes(blob)

    rt = get_runtime()
    meta, sec = _read_billing_secret_bundle()
    meta["qris_image_ext"] = ext
    db.save_provider_config(
        BILLING_PROVIDER_KEY,
        rt.vault.encrypt(json.dumps(sec)),
        meta,
    )
    return get_billing_public_config(include_owner_secrets=True)


def delete_qris_image() -> dict[str, Any]:
    for old_ext in ("png", "jpg", "webp"):
        (config.DATA_DIR / f"billing_qris.{old_ext}").unlink(missing_ok=True)
    rt = get_runtime()
    meta, sec = _read_billing_secret_bundle()
    meta["qris_image_ext"] = ""
    db.save_provider_config(
        BILLING_PROVIDER_KEY,
        rt.vault.encrypt(json.dumps(sec)),
        meta,
    )
    return get_billing_public_config(include_owner_secrets=True)


def quote_custom_order(meta: dict[str, Any], tabs: int, duration_days: int) -> dict[str, Any]:
    """Compute base & normal IDR price for a custom tab/duration selection."""
    min_t = max(1, int(meta.get("custom_min_tabs") or 10))
    max_t = max(min_t, int(meta.get("custom_max_tabs") or 500))
    step_t = max(1, int(meta.get("custom_step_tabs") or 10))
    if tabs < min_t or tabs > max_t:
        raise HTTPException(status_code=400, detail=f"Jumlah tab harus antara {min_t} sampai {max_t}.")
    if step_t > 1 and (tabs % step_t) != 0:
        raise HTTPException(status_code=400, detail=f"Jumlah tab harus kelipatan {step_t}.")
    if duration_days not in (7, 14, 30):
        raise HTTPException(status_code=400, detail="Durasi kalkulator custom harus 7, 14, atau 30 hari.")

    rate10 = max(1000, int(meta.get("custom_rate_per_10_tabs_7d") or 20000))
    norm10 = max(rate10, int(meta.get("custom_normal_per_10_tabs_7d") or 25000))
    disc30 = max(0, min(60, int(meta.get("custom_30d_discount_pct") or 10)))

    units = tabs / 10.0
    if duration_days == 7:
        mult = 1.0
    elif duration_days == 14:
        mult = 2.0
    else:
        mult = 4.0 * (1.0 - disc30 / 100.0)

    def _round_k(val: float) -> int:
        return max(1000, int(round(val / 1000.0) * 1000))

    price = _round_k(units * rate10 * mult)
    normal = _round_k(units * norm10 * (4.0 if duration_days == 30 else mult))
    return {
        "tabs": int(tabs),
        "duration_days": int(duration_days),
        "price_idr": price,
        "normal_price_idr": normal,
        "has_promo": price < normal,
        "plan_name": f"Custom {int(tabs)} Tab ({int(duration_days)} Hari)",
    }


def enrich_order_for_client(order: dict[str, Any], *, include_qr_svg: bool = True) -> dict[str, Any]:
    out = dict(order)
    if include_qr_svg and out.get("qris_payload") and out.get("status") in ("pending", "awaiting_confirm"):
        out["qr_svg_data_uri"] = render_qr_svg_data_uri(out["qris_payload"])
    else:
        out["qr_svg_data_uri"] = ""
    return out


def _resolve_plan_or_custom(
    meta: dict[str, Any], payload: BillingOrderCreatePayload
) -> tuple[int | None, str, int, int, int, str]:
    apply_mode = payload.apply_mode if payload.apply_mode in ("auto", "extend", "add_tabs") else "auto"
    if payload.plan_id is not None:
        plan = billing_repo.get_billing_plan(payload.plan_id)
        if not plan or not plan["enabled"]:
            raise HTTPException(status_code=404, detail="Paket tidak ditemukan atau sedang nonaktif.")
        return (
            int(plan["id"]),
            plan["name"],
            int(plan["tabs"]),
            int(plan["duration_days"]),
            int(plan["effective_price_idr"]),
            apply_mode,
        )
    if not meta.get("custom_calc_enabled", True):
        raise HTTPException(status_code=400, detail="Kalkulator custom sedang nonaktif.")
    if payload.custom_tabs is None or payload.custom_days is None:
        raise HTTPException(status_code=400, detail="Pilih paket atau isi jumlah tab & durasi.")
    q = quote_custom_order(meta, int(payload.custom_tabs), int(payload.custom_days))
    return None, q["plan_name"], q["tabs"], q["duration_days"], q["price_idr"], apply_mode


def create_member_order(user: dict[str, Any], payload: BillingOrderCreatePayload) -> dict[str, Any]:
    meta, sec = _read_billing_secret_bundle()
    if not meta.get("enabled", True):
        raise HTTPException(status_code=400, detail="Pembayaran sedang dinonaktifkan sementara oleh Owner.")

    static_qris = (sec.get("qris_static_payload") or "").strip()
    has_img = get_qris_image_path(meta) is not None
    if not static_qris and not has_img:
        raise HTTPException(
            status_code=400,
            detail="QRIS Owner belum dikonfigurasi. Hubungi Owner untuk mengaktifkan pembayaran.",
        )

    plan_id, plan_name, tabs, duration_days, base_amount, apply_mode = _resolve_plan_or_custom(meta, payload)
    qris_builder = (lambda amt: build_dynamic_qris(static_qris, amt)) if static_qris else None
    order = billing_repo.create_billing_order(
        user_id=int(user["id"]),
        plan_id=plan_id,
        plan_name=plan_name,
        tabs=tabs,
        duration_days=duration_days,
        apply_mode=apply_mode,
        base_amount=base_amount,
        use_unique_code=bool(meta.get("use_unique_code", True)),
        expiry_minutes=int(meta.get("order_expiry_minutes") or 30),
        qris_builder=qris_builder,
        provider="qris_manual",
        order_kind="plan",
    )
    return enrich_order_for_client(order, include_qr_svg=True)


def create_balance_topup_order(user: dict[str, Any], amount_idr: int) -> dict[str, Any]:
    """Create a custom balance top-up order via QRIS (strictly enforced minimum Rp 20.000)."""
    meta, sec = _read_billing_secret_bundle()
    if not meta.get("enabled", True):
        raise HTTPException(status_code=400, detail="Top-Up sedang dinonaktifkan sementara oleh Owner.")

    static_qris = (sec.get("qris_static_payload") or "").strip()
    has_img = get_qris_image_path(meta) is not None
    if not static_qris and not has_img:
        raise HTTPException(
            status_code=400,
            detail="QRIS Owner belum dikonfigurasi. Hubungi Owner untuk mengaktifkan top-up.",
        )

    min_topup = max(MIN_TOPUP_IDR, int(meta.get("min_topup_idr") or MIN_TOPUP_IDR))
    amt = int(amount_idr)
    if amt < min_topup:
        raise HTTPException(status_code=400, detail=f"Minimal top-up saldo adalah Rp {min_topup:,}.")
    if amt > 50_000_000:
        raise HTTPException(status_code=400, detail="Maksimal top-up per transaksi adalah Rp 50.000.000.")

    qris_builder = (lambda total_amt: build_dynamic_qris(static_qris, total_amt)) if static_qris else None
    order = billing_repo.create_billing_order(
        user_id=int(user["id"]),
        plan_id=None,
        plan_name=f"Top-Up Saldo Rp {amt:,}",
        tabs=0,
        duration_days=0,
        apply_mode="auto",
        base_amount=amt,
        use_unique_code=bool(meta.get("use_unique_code", True)),
        expiry_minutes=int(meta.get("order_expiry_minutes") or 30),
        qris_builder=qris_builder,
        provider="qris_manual",
        order_kind="topup",
    )
    return enrich_order_for_client(order, include_qr_svg=True)


def purchase_plan_with_balance(
    user: dict[str, Any], payload: BillingOrderCreatePayload
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Purchase a catalog plan or custom tab calculation directly from the user's IDR balance."""
    meta, _ = _read_billing_secret_bundle()
    plan_id, plan_name, tabs, duration_days, base_amount, apply_mode = _resolve_plan_or_custom(meta, payload)
    try:
        return billing_repo.pay_order_with_balance(
            user_id=int(user["id"]),
            plan_id=plan_id,
            plan_name=plan_name,
            tabs=tabs,
            duration_days=duration_days,
            apply_mode=apply_mode,
            amount_idr=base_amount,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def _parse_numeric_amount(raw: int | float | str | None) -> int | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        val = int(round(float(raw)))
        return val if val >= 1000 else None
    s = str(raw).strip()
    if not s:
        return None
    s = re.sub(r"[.,]00$", "", s)
    digits = re.sub(r"[^\d]", "", s)
    if not digits:
        return None
    val = int(digits)
    return val if val >= 1000 else None


def is_outgoing_mutasi_text(text: str) -> bool:
    low = (text or "").lower()
    return any(marker in low for marker in OUTGOING_MUTASI_MARKERS)


def extract_idr_amounts_from_text(text: str) -> list[int]:
    """Extract candidate IDR integer amounts from Indonesian QRIS/bank notification text."""
    if not text:
        return []
    found: list[int] = []
    seen: set[int] = set()

    # Priority 1: Explicit currency prefixes (Rp / IDR)
    for m in re.finditer(r"(?:rp\.?|idr)\s*([0-9]{1,3}(?:[.,][0-9]{3})+|[0-9]{4,9})(?:[.,]00)?\b", text, re.I):
        num = int(re.sub(r"[.,]", "", m.group(1)))
        if 1000 <= num <= 500_000_000 and num not in seen:
            seen.add(num)
            found.append(num)

    # Priority 2: Thousand-grouped standalone numbers (e.g. 20.147 or 20,147)
    for m in re.finditer(r"\b([0-9]{1,3}(?:[.,][0-9]{3})+)(?:[.,]00)?\b", text):
        num = int(re.sub(r"[.,]", "", m.group(1)))
        if 1000 <= num <= 500_000_000 and num not in seen:
            seen.add(num)
            found.append(num)

    # Priority 3: Plain 4-8 digit integers (fallback when MacroDroid sends raw amount)
    if not found:
        for m in re.finditer(r"\b([0-9]{4,8})\b", text):
            num = int(m.group(1))
            if 1000 <= num <= 500_000_000 and num not in seen:
                seen.add(num)
                found.append(num)

    return found


def verify_webhook_token(provided_token: str) -> bool:
    _, sec = _read_billing_secret_bundle()
    expected = str(sec.get("webhook_token") or "")
    if not expected or not provided_token:
        return False
    return hmac.compare_digest(provided_token.strip(), expected)


def process_mutasi_webhook(
    *,
    amount: int | float | str | None,
    text: str,
    title: str,
    app_name: str,
    direction: str,
    external_ref: str,
) -> dict[str, Any]:
    """Match an incoming QRIS/bank notification amount to a unique pending order and auto-activate."""
    combined_text = " ".join(x for x in (title, text) if x).strip()
    if direction.strip().lower() not in ("in", "credit", "masuk") and is_outgoing_mutasi_text(combined_text):
        return {"ok": True, "matched": False, "reason": "ignored_outgoing_notification"}

    candidates: list[int] = []
    explicit_amt = _parse_numeric_amount(amount)
    if explicit_amt is not None:
        candidates.append(explicit_amt)
    for amt in extract_idr_amounts_from_text(combined_text):
        if amt not in candidates:
            candidates.append(amt)

    if not candidates:
        return {"ok": True, "matched": False, "reason": "no_amount_detected"}

    for amt in candidates:
        matches = billing_repo.find_open_orders_by_amount(amt)
        if len(matches) == 1:
            target = matches[0]
            note = f"Auto-match Rp {amt:,}" + (f" ({app_name.strip()[:40]})" if app_name.strip() else "")
            order, quota, newly_activated = billing_repo.activate_paid_order(
                int(target["id"]),
                paid_via="webhook_mutasi",
                verified_note=note,
                external_ref=external_ref or f"mutasi-{amt}",
                allow_expired_manual=False,
            )
            rt = get_runtime()
            if newly_activated:
                if order.get("order_kind") == "topup":
                    msg = (
                        f"[Billing] Top-Up {order['order_code']} ({order['username']}) LUNAS otomatis via mutasi Rp {amt:,} "
                        f"-> +Rp {quota.get('added_balance_idr', 0):,} (Saldo: Rp {quota.get('balance_idr', 0):,})."
                    )
                else:
                    msg = (
                        f"[Billing] Order {order['order_code']} ({order['username']}) LUNAS otomatis via mutasi Rp {amt:,} "
                        f"-> {quota['max_tabs']} tabs aktif!"
                    )
                rt.fleet.push_event("success", msg)
            return {
                "ok": True,
                "matched": True,
                "newly_activated": newly_activated,
                "order": order,
                "quota": quota,
            }
        if len(matches) > 1:
            return {
                "ok": True,
                "matched": False,
                "reason": "ambiguous_amount",
                "amount": amt,
                "candidate_orders": [m["order_code"] for m in matches],
            }

    return {"ok": True, "matched": False, "reason": "no_matching_pending_order", "amounts_checked": candidates}
