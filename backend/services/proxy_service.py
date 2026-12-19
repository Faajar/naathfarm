"""Proxy parsing, URnetwork sync, and residential sticky gateway service."""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import HTTPException

from backend.logging_config import redact_secrets
from backend.runtime import get_runtime
from backend.schemas.proxies import CaptchaSolverPayload, PremiumGatewayPayload
import db
from proxy_bridge import expand_gateway_template, mask_proxy_display, parse_country_pool, parse_proxy_url, test_proxy_health
import urnetwork


def normalize_proxy_line(raw: str) -> tuple[str, str, str] | None:
    """Parse flexible proxy formats (`socks5h://`, `socks5://`, `https://`, `http://`, `ip:port:user:pass`)."""
    s = raw.strip()
    if not s or s.startswith("#"):
        return None
    try:
        parsed = parse_proxy_url(s)
        display, proto = mask_proxy_display(parsed["url"])
        return display, parsed["url"], proto
    except Exception:
        return None


async def sync_urnetwork_token(token: str) -> int:
    """Fetch active proxies from URnetwork API and persist into Smart Proxy pool."""
    rt = get_runtime()
    proxies = await urnetwork.list_ur_proxies(token)
    synced = 0
    for item in proxies:
        chosen = item.get("socks_url") or item.get("https_url")
        if not chosen:
            continue
        try:
            display, proto = mask_proxy_display(chosen)
        except Exception:
            continue
        db.add_proxy(
            display=display,
            encrypted_url=rt.vault.encrypt(chosen),
            group_name="URnetwork",
            pool_type="smart",
            protocol=proto,
            country=item.get("country") or "",
            external_id=item.get("external_id") or "",
        )
        synced += 1
    return synced


def save_gateway_config(
    provider_key: str,
    payload: PremiumGatewayPayload,
    *,
    default_provider_name: str,
    default_country: str,
    missing_tpl_detail: str,
    fixed_depletion_mode: str | None = None,
) -> dict[str, Any]:
    """Validate, encrypt, and persist a Smart or Premium residential gateway template."""
    rt = get_runtime()
    existing = db.get_provider_config(provider_key)
    prev_meta = (existing or {}).get("meta") or {}
    tpl = payload.template_url.strip()

    normalized_cc = ",".join(parse_country_pool(payload.default_country, fallback=default_country))
    if tpl:
        sample = expand_gateway_template(
            tpl, 1, "t1", normalized_cc, payload.session_ttl_min
        )
        try:
            display_host, _ = mask_proxy_display(sample)
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail=f"Format Gateway Template tidak valid: {redact_secrets(str(exc))}",
            )
        enc_secret = rt.vault.encrypt(tpl)
    elif existing and existing.get("encrypted_secret"):
        enc_secret = existing["encrypted_secret"]
        display_host = prev_meta.get("display_host", "")
    else:
        raise HTTPException(status_code=400, detail=missing_tpl_detail)

    mode = (
        fixed_depletion_mode
        if fixed_depletion_mode is not None
        else ("pause" if payload.depletion_mode == "pause" else "fallback_standard")
    )
    meta = {
        **prev_meta,
        "provider_name": payload.provider_name.strip() or default_provider_name,
        "display_host": display_host,
        "default_country": normalized_cc,
        "session_ttl_min": payload.session_ttl_min,
        "quota_gb": payload.quota_gb,
        "cost_per_gb": payload.cost_per_gb,
        "depletion_mode": mode,
        "bytes_used": int(prev_meta.get("bytes_used") or 0),
    }
    db.save_provider_config(provider_key, enc_secret, meta)
    return {"ok": True, "display_host": display_host, "meta": meta}


def save_captcha_config(payload: CaptchaSolverPayload) -> dict[str, Any]:
    """Persist the Roblox captchav2 solver config (owner-only). The API key is
    stored AES-256-GCM via the vault; a blank api_key keeps the stored key."""
    rt = get_runtime()
    existing = db.get_provider_config("captcha_solver")
    key = (payload.api_key or "").strip()
    if key:
        enc_secret = rt.vault.encrypt(key)
    elif existing and existing.get("encrypted_secret"):
        enc_secret = existing["encrypted_secret"]
    else:
        enc_secret = ""
    meta = {
        "enabled": bool(payload.enabled),
        "backend": ((payload.backend or "").strip().lower() or "robloxsolver")[:32],
        "solver_url": ((payload.solver_url or "").strip() or "https://api.robloxsolver.com")[:300],
    }
    db.save_provider_config("captcha_solver", enc_secret, meta)
    return {"ok": True, "meta": meta, "has_key": bool(enc_secret)}


def get_captcha_config() -> dict[str, Any]:
    """Return the captcha solver config (never the raw key -- only has_key)."""
    cfg = db.get_provider_config("captcha_solver")
    if not cfg:
        return {"configured": False, "has_key": False, "meta": {}}
    return {
        "configured": True,
        "has_key": bool(cfg.get("encrypted_secret")),
        "meta": cfg.get("meta") or {},
    }


async def test_gateway_config(
    provider_key: str,
    *,
    label: str,
    default_country: str,
    default_ttl: int,
    timeout: float,
    missing_detail: str,
) -> dict[str, Any]:
    """Run an active health probe against a configured residential gateway template."""
    rt = get_runtime()
    cfg = db.get_provider_config(provider_key)
    if not cfg or not cfg.get("encrypted_secret"):
        raise HTTPException(status_code=400, detail=missing_detail)
    meta = cfg.get("meta") or {}
    tpl = rt.vault.decrypt(cfg["encrypted_secret"])
    cc_pool = parse_country_pool(meta.get("default_country"), fallback=default_country)
    cc = cc_pool[0]
    ttl = int(meta.get("session_ttl_min") or default_ttl)
    sample = expand_gateway_template(tpl, 999, secrets.token_hex(2), cc, ttl)
    res = await test_proxy_health(sample, timeout=timeout)
    if res["ok"]:
        meta["last_ping_ms"] = res["ping_ms"]
        meta["last_exit_ip"] = res["exit_ip"]
        meta["last_country"] = res["country"] or cc
        db.save_provider_config(provider_key, cfg["encrypted_secret"], meta)
        rt.fleet.push_event(
            "success",
            f"{label} OK! {meta['last_country']} · {round(res['ping_ms'])} ms ({res['exit_ip']})",
        )
    else:
        rt.fleet.push_event("error", f"{label} test gagal: {redact_secrets(str(res.get('error') or ''))}")
    return res
