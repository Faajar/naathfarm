"""Proxy pools, URnetwork integration, Premium Gateway, and SmartProxy Gateway routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.dependencies import check_vault_access, require_owner, require_user
from backend.runtime import get_runtime
from backend.schemas.proxies import (
    CaptchaSolverPayload,
    PremiumFallbackPayload,
    PremiumGatewayPayload,
    PremiumTopupPayload,
    ProxyBulkImport,
    ProxySpreadRequest,
    ProxyTestRequest,
    ProxyToggle,
    SmartRegionSelectPayload,
    UrConnectPayload,
    UrProvisionPayload,
)
from backend.services.proxy_service import (
    get_captcha_config,
    normalize_proxy_line,
    save_captcha_config,
    save_gateway_config,
    sync_urnetwork_token,
    test_gateway_config,
)
import db
from proxy_bridge import mask_proxy_display
import urnetwork

router = APIRouter(tags=["proxies"])


# ---------- Proxy Pool Routes ----------


@router.post("/api/proxies/bulk")
async def bulk_import_proxies(payload: ProxyBulkImport, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    pool_type = "smart" if payload.pool_type == "smart" else "custom"
    if pool_type == "smart":
        require_owner(request)
    added = 0
    for raw in payload.raw_lines.splitlines():
        parsed = normalize_proxy_line(raw)
        if not parsed:
            continue
        display, url, proto = parsed
        db.add_proxy(
            display=display,
            encrypted_url=rt.vault.encrypt(url),
            group_name=payload.group_name.strip() or ("SmartPool" if pool_type == "smart" else "Default"),
            pool_type=pool_type,
            protocol=proto,
            country=payload.country.strip().upper(),
            user_id=user["id"] if (pool_type == "custom" and user["id"] > 0) else None,
        )
        added += 1
    if added == 0:
        raise HTTPException(
            status_code=400,
            detail="Format proxy tidak dikenali. Gunakan socks5h://token:x@host:port, https://token.host:port, http://user:pass@ip:port, atau ip:port:user:pass.",
        )
    label = "Smart Proxy Pool" if pool_type == "smart" else "My Proxies"
    rt.fleet.push_event("success", f"Berhasil import {added} proxy ke {label} (AES-256-GCM).")
    return {"added": added, "pool_type": pool_type}


@router.post("/api/proxies/test")
async def test_proxies_api(request: Request, payload: ProxyTestRequest | None = None) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    pids = payload.proxy_ids if payload else None
    ptype = payload.pool_type if payload else None
    if ptype == "smart" and not user.get("is_owner"):
        require_owner(request)
    if not user.get("is_owner"):
        own_ids = {p["id"] for p in db.list_proxies(include_secret=False, pool_type="custom", user_id=user["id"])}
        pids = [i for i in pids if i in own_ids] if pids else list(own_ids)
        ptype = "custom"
    return await rt.fleet.test_proxies(proxy_ids=pids, pool_type=ptype)


@router.post("/api/proxies/spread")
async def spread_proxies_api(request: Request, payload: ProxySpreadRequest | None = None) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    vid = payload.vault_id if payload else None
    if vid is not None:
        check_vault_access(user, db.get_vault(vid))
    return rt.fleet.spread_accounts_evenly(vault_id=vid, user_id=uid)


def _require_proxy_access(
    request: Request,
    user: dict[str, Any],
    proxy_id: int,
    *,
    require_owner_for_external: bool = False,
) -> dict[str, Any]:
    """Fetch a proxy and enforce Owner/member ownership rules."""
    proxy = db.get_proxy(proxy_id)
    if not proxy:
        raise HTTPException(status_code=404, detail="Proxy tidak ditemukan")
    if proxy.get("pool_type") == "smart" or (require_owner_for_external and proxy.get("external_id")):
        require_owner(request)
    elif not user.get("is_owner") and proxy.get("user_id") != user["id"]:
        raise HTTPException(status_code=403, detail="Akses proxy ditolak.")
    return proxy


@router.post("/api/proxies/{proxy_id}/rotate")
async def rotate_proxy_api(proxy_id: int, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    p = _require_proxy_access(request, user, proxy_id, require_owner_for_external=True)
    if p.get("external_id"):
        cfg = db.get_provider_config("urnetwork")
        if not cfg or not cfg.get("encrypted_secret"):
            raise HTTPException(status_code=400, detail="URnetwork API Key belum terhubung.")
        token = rt.vault.decrypt(cfg["encrypted_secret"])
        try:
            await urnetwork.rotate_ur_proxy_exit(token, p["external_id"])
            res = await rt.fleet.test_proxies(proxy_ids=[proxy_id])
            rt.fleet.push_event("success", f"URnetwork exit IP untuk Proxy #{proxy_id} berhasil di-rotate.")
            return {"ok": True, "rotated": True, "test": res}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    res = await rt.fleet.test_proxies(proxy_ids=[proxy_id])
    return {"ok": True, "rotated": False, "test": res}


@router.patch("/api/proxies/{proxy_id}")
async def patch_proxy(proxy_id: int, payload: ProxyToggle, request: Request) -> dict[str, Any]:
    user = require_user(request)
    _require_proxy_access(request, user, proxy_id)
    db.toggle_proxy(proxy_id, payload.enabled)
    return {"ok": True}


@router.delete("/api/proxies/{proxy_id}")
async def remove_proxy(proxy_id: int, request: Request) -> dict[str, Any]:
    user = require_user(request)
    _require_proxy_access(request, user, proxy_id)
    db.delete_proxy(proxy_id)
    return {"ok": True}


@router.delete("/api/proxies")
async def remove_all_proxies(request: Request, pool_type: str | None = None) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    if pool_type != "custom":
        require_owner(request)
    uid = user["id"] if (pool_type == "custom" and user["id"] > 0) else None
    removed = db.clear_proxies(pool_type=pool_type, user_id=uid)
    rt.fleet.push_event("info", f"Menghapus {removed} proxy dari pool.")
    return {"removed": removed}


# ---------- URnetwork Provider Routes (Owner Only) ----------


@router.post("/api/urnetwork/connect")
async def connect_urnetwork_api(payload: UrConnectPayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    raw_in = (payload.api_key or payload.auth_code or "").strip()
    if not raw_in:
        raise HTTPException(status_code=400, detail="Masukkan URnetwork API Key (urn_...) atau Auth Code dari ur.io.")

    token = ""
    is_api_key = raw_in.startswith("urn_")
    is_jwt = raw_in.startswith("eyJ") and raw_in.count(".") == 2

    if is_api_key:
        token = raw_in
    elif is_jwt:
        try:
            await sync_urnetwork_token(raw_in)
            token = raw_in
        except Exception:
            token = ""
    if not token:
        try:
            token = await urnetwork.exchange_auth_code_for_api_key(raw_in)
        except Exception as exc:
            try:
                await sync_urnetwork_token(raw_in)
                token = raw_in
            except Exception:
                msg = f"Gagal auth URnetwork: {exc}"
                rt.fleet.push_event("error", msg)
                raise HTTPException(status_code=400, detail=msg)

    try:
        synced = await sync_urnetwork_token(token)
    except Exception as exc:
        msg = f"Gagal sync proxy URnetwork: {exc}"
        rt.fleet.push_event("error", msg)
        raise HTTPException(status_code=400, detail=msg)

    db.save_provider_config(
        "urnetwork",
        rt.vault.encrypt(token),
        {"synced_count": synced, "key_prefix": token[:10] + "…"},
    )
    rt.fleet.push_event("success", f"[Owner] URnetwork (ur.io) terhubung! {synced} proxy disinkronkan ke Smart Proxy Pool.")
    return {"ok": True, "synced": synced}


@router.delete("/api/urnetwork/disconnect")
async def disconnect_urnetwork_api(request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    db.delete_provider_config("urnetwork")
    rt.fleet.push_event("info", "[Owner] Koneksi API URnetwork diputuskan.")
    return {"ok": True}


@router.post("/api/urnetwork/sync")
async def sync_urnetwork_api(request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    cfg = db.get_provider_config("urnetwork")
    if not cfg or not cfg.get("encrypted_secret"):
        raise HTTPException(status_code=400, detail="URnetwork belum terhubung.")
    token = rt.vault.decrypt(cfg["encrypted_secret"])
    try:
        synced = await sync_urnetwork_token(token)
        db.save_provider_config(
            "urnetwork",
            cfg["encrypted_secret"],
            {**(cfg.get("meta") or {}), "synced_count": synced},
        )
        rt.fleet.push_event("success", f"[Owner] Sync URnetwork selesai: {synced} proxy aktif di Smart Proxy Pool.")
        return {"ok": True, "synced": synced}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/urnetwork/provision")
async def provision_urnetwork_api(payload: UrProvisionPayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    cfg = db.get_provider_config("urnetwork")
    if not cfg or not cfg.get("encrypted_secret"):
        raise HTTPException(status_code=400, detail="Hubungkan URnetwork API Key dulu.")
    token = rt.vault.decrypt(cfg["encrypted_secret"])
    created_ids: list[int] = []
    errors: list[str] = []
    countries = payload.countries or ["AUTO"]
    for cc in countries:
        for idx in range(payload.count_per_country):
            try:
                res = await urnetwork.create_ur_proxy(
                    token=token,
                    country_query=cc,
                    protocol=payload.protocol,
                    residential_only=payload.residential_only,
                    unique_exit=payload.unique_exit,
                    device_name=f"NaathFarm-{cc.upper()}-{idx + 1}",
                )
                display, proto = mask_proxy_display(res["url"])
                pid = db.add_proxy(
                    display=display,
                    encrypted_url=rt.vault.encrypt(res["url"]),
                    group_name="URnetwork",
                    pool_type="smart",
                    protocol=proto,
                    country=res["country"],
                    external_id=res["external_id"],
                )
                created_ids.append(pid)
            except Exception as exc:
                errors.append(f"{cc}: {exc}")
    if created_ids:
        await rt.fleet.test_proxies(proxy_ids=created_ids)
    rt.fleet.push_event(
        "success" if created_ids else "error",
        f"[Owner] Provision URnetwork: {len(created_ids)} proxy baru dibuat"
        + (f" ({len(errors)} gagal)" if errors else "."),
    )
    return {"created": len(created_ids), "proxy_ids": created_ids, "errors": errors[:5]}


# ---------- Premium Proxy Gateway Routes (Owner Only) ----------


@router.post("/api/premium-proxy/config")
async def save_premium_gateway_api(payload: PremiumGatewayPayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    res = save_gateway_config(
        "premium_gateway",
        payload,
        default_provider_name="Residential Gateway",
        default_country="SG",
        missing_tpl_detail="Masukkan URL Gateway Template dulu (misal http://user-session-{session}:pass@gate.provider.com:7000).",
    )
    rt.fleet.push_event("success", f"[Owner] Premium Proxy Gateway '{res['meta']['provider_name']}' disimpan (AES-256-GCM).")
    return {"ok": True, "display_host": res["display_host"]}


@router.post("/api/premium-proxy/test")
async def test_premium_gateway_api(request: Request) -> dict[str, Any]:
    require_owner(request)
    return await test_gateway_config(
        "premium_gateway",
        label="Premium Gateway",
        default_country="SG",
        default_ttl=60,
        timeout=12.0,
        missing_detail="Premium Proxy Gateway belum dikonfigurasi.",
    )


@router.post("/api/premium-proxy/topup")
async def topup_premium_gateway_api(payload: PremiumTopupPayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    cfg = db.get_provider_config("premium_gateway")
    if not cfg:
        raise HTTPException(status_code=400, detail="Simpan konfigurasi Premium Proxy Gateway dulu.")
    meta = cfg.get("meta") or {}
    if payload.reset_used:
        meta["bytes_used"] = 0
    meta["quota_gb"] = round(float(meta.get("quota_gb") or 0.0) + float(payload.add_gb), 2)
    db.save_provider_config("premium_gateway", cfg["encrypted_secret"], meta)
    rt.fleet.push_event("success", f"[Owner] Quota Premium Proxy ditambah +{payload.add_gb} GB (total {meta['quota_gb']} GB).")
    return {"ok": True, "quota_gb": meta["quota_gb"]}


@router.post("/api/premium-proxy/fallback")
async def set_premium_fallback_api(payload: PremiumFallbackPayload, request: Request) -> dict[str, Any]:
    require_owner(request)
    cfg = db.get_provider_config("premium_gateway")
    mode = "pause" if payload.depletion_mode == "pause" else "fallback_standard"
    if cfg:
        meta = {**(cfg.get("meta") or {}), "depletion_mode": mode}
        db.save_provider_config("premium_gateway", cfg["encrypted_secret"], meta)
    return {"ok": True, "depletion_mode": mode}


@router.delete("/api/premium-proxy/config")
async def delete_premium_gateway_api(request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    db.delete_provider_config("premium_gateway")
    rt.fleet.push_event("info", "[Owner] Konfigurasi Premium Proxy Gateway dihapus.")
    return {"ok": True}


# ---------- Smart Proxy Residential Sticky Gateway Routes ----------


@router.post("/api/smart-proxy/config")
async def save_smart_gateway_api(payload: PremiumGatewayPayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    res = save_gateway_config(
        "smart_gateway",
        payload,
        default_provider_name="FlameProxies Residential",
        default_country="ID",
        missing_tpl_detail="Masukkan URL Smart Proxy Gateway Template dulu.",
        fixed_depletion_mode="pause",
    )
    meta = res["meta"]
    rt.fleet.push_event("success", f"[Owner] Smart Proxy Gateway '{meta['provider_name']}' disimpan ({meta['default_country']}).")
    return {"ok": True, "display_host": res["display_host"]}


@router.post("/api/smart-proxy/test")
async def test_smart_gateway_api(request: Request) -> dict[str, Any]:
    require_owner(request)
    return await test_gateway_config(
        "smart_gateway",
        label="Smart Proxy",
        default_country="ID",
        default_ttl=1440,
        timeout=15.0,
        missing_detail="Smart Proxy Gateway belum dikonfigurasi.",
    )


@router.delete("/api/smart-proxy/config")
async def delete_smart_gateway_api(request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    db.delete_provider_config("smart_gateway")
    rt.fleet.push_event("info", "[Owner] Smart Proxy Gateway dihapus.")
    return {"ok": True}


# ---------- Roblox captchav2 Solver Routes (Owner Only) ----------


@router.post("/api/captcha-solver/config")
async def save_captcha_solver_api(
    payload: CaptchaSolverPayload, request: Request
) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    res = save_captcha_config(payload)
    state = "AKTIF" if res["meta"]["enabled"] else "NONAKTIF"
    rt.fleet.push_event(
        "success",
        f"[Owner] Captcha solver captchav2 {state} (backend '{res['meta']['backend']}').",
    )
    return res


@router.get("/api/captcha-solver/config")
async def get_captcha_solver_api(request: Request) -> dict[str, Any]:
    require_owner(request)
    return get_captcha_config()


@router.delete("/api/captcha-solver/config")
async def delete_captcha_solver_api(request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    db.delete_provider_config("captcha_solver")
    rt.fleet.push_event("info", "[Owner] Konfigurasi captcha solver dihapus.")
    return {"ok": True}


@router.post("/api/smart-proxy/select-region")
async def select_smart_region_api(payload: SmartRegionSelectPayload, request: Request) -> dict[str, Any]:
    """Allow any user to pick Auto or specific Country/Region(s) for their own folder(s) on Smart Proxy."""
    user = require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    vault_id = payload.vault_id
    mode = "countries" if payload.mode == "countries" else "smart"
    raw_cc = payload.countries or []
    countries = [str(c).strip().upper() for c in raw_cc if str(c).strip()][:12]
    if mode == "countries" and not countries:
        mode = "smart"

    user_vaults = db.list_vaults(user_id=uid)
    targets = [v for v in user_vaults if vault_id is None or int(v["id"]) == int(vault_id)]
    if not targets:
        raise HTTPException(status_code=404, detail="Folder tidak ditemukan.")

    updated = db.update_vaults_proxy_region([int(v["id"]) for v in targets], mode, countries)
    return {"ok": True, "updated": updated, "mode": mode, "countries": countries}
