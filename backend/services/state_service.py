"""Dashboard state snapshot composer (shared by GET /api/state and /ws)."""

from __future__ import annotations

from typing import Any

from backend.dependencies import is_owner_only_game, is_owner_only_place, redact_owner_only_settings
from backend.runtime import get_runtime
from backend.services.auth_service import public_user
from backend.services.trackstats_service import aggregate_trackstats
from database.repositories import billing as billing_repo
import db
from runtime_guards import classify_issue_reason
import urnetwork


def _build_countries_summary(
    proxies_list: list[dict[str, Any]],
    smart_proxies: list[dict[str, Any]],
    smart_gw_configured: bool,
) -> list[dict[str, Any]]:
    country_buckets: dict[str, list[dict[str, Any]]] = {}
    for p in (smart_proxies or proxies_list):
        if not p["enabled"]:
            continue
        cc = (p.get("country") or "").upper()
        if cc:
            country_buckets.setdefault(cc, []).append(p)

    countries_summary: list[dict[str, Any]] = []
    seen_cc: set[str] = set()
    for cinfo in urnetwork.POPULAR_COUNTRIES:
        cc = cinfo["code"]
        seen_cc.add(cc)
        plist = country_buckets.get(cc, [])
        healthy_n = sum(1 for p in plist if p.get("health") in ("healthy", "untested"))
        unstable_n = sum(1 for p in plist if p.get("health") in ("unstable", "dead"))
        assigned_n = sum(int(p.get("assigned_accounts") or 0) for p in plist)
        pings = [float(p["ping_ms"]) for p in plist if float(p.get("ping_ms") or 0) > 0]
        avg_ping = round(sum(pings) / len(pings), 0) if pings else 0
        if not plist:
            if smart_gw_configured:
                load_label = "Quiet"
                healthy_n = 1
            else:
                load_label = "None"
        elif unstable_n >= len(plist):
            load_label = "Unstable"
        elif assigned_n >= len(plist) * 15 or avg_ping >= 4500:
            load_label = "Busy"
        elif assigned_n >= len(plist) * 5 or avg_ping >= 2500:
            load_label = "Average"
        else:
            load_label = "Quiet"
        countries_summary.append(
            {
                "code": cc,
                "name": cinfo["name"],
                "count": len(plist) if plist else (1 if smart_gw_configured else 0),
                "gateway": bool(smart_gw_configured and not plist),
                "healthy": healthy_n,
                "accounts": assigned_n,
                "avg_ping_ms": avg_ping,
                "status": load_label,
            }
        )

    for cc, plist in sorted(country_buckets.items()):
        if cc in seen_cc:
            continue
        countries_summary.append(
            {
                "code": cc,
                "name": cc,
                "count": len(plist),
                "healthy": sum(1 for p in plist if p.get("health") in ("healthy", "untested")),
                "accounts": sum(int(p.get("assigned_accounts") or 0) for p in plist),
                "avg_ping_ms": 0,
                "status": "Quiet",
            }
        )
    return countries_summary


def _gateway_quota_stats(meta: dict[str, Any]) -> tuple[int, float, float, float]:
    """Compute `(bytes_used, used_gb, quota_gb, left_gb)` for a residential gateway provider."""
    used_bytes = int(meta.get("bytes_used") or 0)
    used_gb = round(used_bytes / 1_000_000_000.0, 4)
    quota_gb = float(meta.get("quota_gb") or 0.0)
    left_gb = round(max(0.0, quota_gb - used_gb), 3) if quota_gb > 0 else 0.0
    return used_bytes, used_gb, quota_gb, left_gb


def build_smartproxy_summary(
    accounts: list[dict[str, Any]],
    proxies_list: list[dict[str, Any]],
    is_owner: bool,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build role-filtered proxy list and SmartProxy/Premium gateway summary."""
    rt = get_runtime()
    providers = db.get_provider_configs(("urnetwork", "smart_gateway", "premium_gateway"))
    ur_cfg = providers.get("urnetwork")
    smart_gw_cfg = providers.get("smart_gateway")
    smart_gw_configured = smart_gw_cfg is not None and bool(smart_gw_cfg.get("encrypted_secret"))
    smart_gw_meta = (smart_gw_cfg or {}).get("meta") or {}
    smart_gw_bytes, smart_gw_used_gb, smart_gw_quota_gb, smart_gw_left_gb = _gateway_quota_stats(smart_gw_meta)

    smart_proxies = [p for p in proxies_list if p.get("pool_type") == "smart"]
    custom_proxies = [p for p in proxies_list if p.get("pool_type") != "smart"]
    visible_proxies = proxies_list if is_owner else custom_proxies

    countries_summary = _build_countries_summary(proxies_list, smart_proxies, smart_gw_configured)

    prem_cfg = providers.get("premium_gateway")
    prem_meta = (prem_cfg or {}).get("meta") or {}
    prem_bytes, prem_used_gb, prem_quota_gb, prem_left_gb = _gateway_quota_stats(prem_meta)
    prem_accounts = sum(1 for a in accounts if a.get("vault_proxy_mode") == "premium")
    prem_running = sum(1 for a in accounts if a.get("vault_proxy_mode") == "premium" and a["status"] == "running")

    smart_protected = sum(
        1
        for a in accounts
        if a.get("assigned_proxy_id")
        or a.get("vault_proxy_mode") == "premium"
        or (smart_gw_configured and (a.get("vault_proxy_mode") or "smart") in ("smart", "countries"))
    )

    summary = {
        "bridge_port": rt.fleet.proxy_bridge.port if is_owner else 0,
        "smart_count": len(smart_proxies),
        "smart_enabled": sum(1 for p in smart_proxies if p["enabled"]),
        "custom_count": len(custom_proxies),
        "healthy_count": (
            sum(1 for p in proxies_list if p["enabled"] and p.get("health") in ("healthy", "untested"))
            + (1 if smart_gw_configured else 0)
        ),
        "accounts_assigned": smart_protected,
        "total_bytes": (sum(int(p.get("bytes_used") or 0) for p in proxies_list) + prem_bytes + smart_gw_bytes) if is_owner else 0,
        "proxied_bytes": (
            int(getattr(rt.fleet.proxy_bridge, "proxied_bytes", 0) or 0)
            + int(getattr(rt.fleet, "_remote_proxied_bytes", 0) or 0)
        ) if is_owner else 0,
        "direct_cdn_bytes": (
            int(getattr(rt.fleet.proxy_bridge, "direct_cdn_bytes", 0) or 0)
            + int(getattr(rt.fleet, "_remote_direct_cdn_bytes", 0) or 0)
        ) if is_owner else 0,
        "urnetwork_connected": (ur_cfg is not None) if is_owner else False,
        "urnetwork_meta": (ur_cfg or {}).get("meta", {}) if is_owner else {},
        "countries": countries_summary,
        "gateway": (
            {
                "configured": smart_gw_configured,
                "provider_name": smart_gw_meta.get("provider_name") or "Smart Residential",
                "display_host": smart_gw_meta.get("display_host") or "",
                "default_country": smart_gw_meta.get("default_country") or "ID",
                "session_ttl_min": int(smart_gw_meta.get("session_ttl_min") or 1440),
                "quota_gb": smart_gw_quota_gb,
                "bytes_used": smart_gw_bytes,
                "used_gb": smart_gw_used_gb,
                "left_gb": smart_gw_left_gb,
                "cost_per_gb": float(smart_gw_meta.get("cost_per_gb") or 0.50),
                "last_ping_ms": float(smart_gw_meta.get("last_ping_ms") or 0.0),
                "last_exit_ip": smart_gw_meta.get("last_exit_ip") or "",
                "last_country": smart_gw_meta.get("last_country") or "",
            }
            if is_owner
            else {
                "configured": smart_gw_configured,
                "default_country": smart_gw_meta.get("default_country") or "ID",
                "included": True,
            }
        ),
        "premium": (
            {
                "configured": prem_cfg is not None and bool(prem_cfg.get("encrypted_secret")),
                "provider_name": prem_meta.get("provider_name") or "Not configured",
                "display_host": prem_meta.get("display_host") or "",
                "default_country": prem_meta.get("default_country") or "SG",
                "session_ttl_min": int(prem_meta.get("session_ttl_min") or 60),
                "quota_gb": prem_quota_gb,
                "bytes_used": prem_bytes,
                "used_gb": prem_used_gb,
                "left_gb": prem_left_gb,
                "cost_per_gb": float(prem_meta.get("cost_per_gb") or 0.70),
                "depletion_mode": prem_meta.get("depletion_mode") or "fallback_standard",
                "last_ping_ms": float(prem_meta.get("last_ping_ms") or 0.0),
                "last_exit_ip": prem_meta.get("last_exit_ip") or "",
                "last_country": prem_meta.get("last_country") or "",
                "accounts_total": prem_accounts,
                "accounts_running": prem_running,
            }
            if is_owner
            else {
                "configured": prem_cfg is not None and bool(prem_cfg.get("encrypted_secret")),
                "default_country": prem_meta.get("default_country") or "SG",
                "accounts_total": prem_accounts,
                "accounts_running": prem_running,
            }
        ),
    }
    return visible_proxies, summary


def build_visible_accounts(accounts: list[dict[str, Any]], is_owner: bool) -> list[dict[str, Any]]:
    """Apply role-based telemetry redaction and attach structured issue classification."""
    visible_accounts: list[dict[str, Any]] = []
    for a in accounts:
        row = dict(a) if is_owner else {k: v for k, v in a.items() if k not in ("ram_mb", "cpu_pct")}
        if row.get("status") == "issue":
            icode, ilbl = classify_issue_reason(row.get("last_error") or "", row.get("activity") or "")
            row["issue_code"] = icode
            row["issue_label"] = ilbl
        else:
            row["issue_code"] = ""
            row["issue_label"] = ""
        visible_accounts.append(row)
    return visible_accounts


def build_state_snapshot(user: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compose the full live state payload for `GET /api/state` and `/ws`."""
    rt = get_runtime()
    uid = user["id"] if (user and int(user.get("id") or 0) > 0) else None
    is_owner = bool(user and user.get("is_owner"))

    with db.connection_scope():
        accounts = db.list_accounts(user_id=uid)
        proxies_list = db.list_proxies(include_secret=False, user_id=uid)
        visible_proxies, smartproxy_summary = build_smartproxy_summary(accounts, proxies_list, is_owner)
        vaults_list = db.list_vaults(user_id=uid)
        all_games = db.list_games()
        owner_only_game_ids = {int(g["id"]) for g in all_games if is_owner_only_game(g)}
        games_list = all_games if is_owner else [g for g in all_games if int(g["id"]) not in owner_only_game_ids]
        if not is_owner and owner_only_game_ids:
            vaults_list = [v for v in vaults_list if int(v.get("game_id") or 0) not in owner_only_game_ids]
            accounts = [a for a in accounts if int(a.get("game_id") or 0) not in owner_only_game_ids]
        scripts_list = db.list_scripts() if is_owner else []
        profiles_raw = db.list_profiles()
        if not is_owner:
            profiles_raw = [p for p in profiles_raw if not is_owner_only_place(p.get("place_id"))]
        game_settings = db.get_game_settings(user_id=uid)
        vault_game_settings = db.list_vault_game_settings(user_id=uid)

    running = sum(1 for a in accounts if a["status"] == "running")
    waiting = sum(1 for a in accounts if a["status"] in ("waiting", "joining"))
    issues = sum(1 for a in accounts if a["status"] == "issue")
    spares_ready = sum(1 for a in accounts if a["is_spare"] and a["status"] in ("idle", "stopped"))
    total_tab_ram = round(sum(a["ram_mb"] for a in accounts if a["status"] in ("running", "joining")), 1)
    avg_tab_ram = round(total_tab_ram / running, 1) if running > 0 else 0.0

    trackstats = aggregate_trackstats(accounts, running)

    acc_by_game: dict[int, int] = {}
    for a in accounts:
        gid = int(a.get("game_id") or 0)
        acc_by_game[gid] = acc_by_game.get(gid, 0) + 1
    for g in games_list:
        g["account_count"] = acc_by_game.get(int(g["id"]), 0)

    own_aids = {a["id"] for a in accounts}
    visible_events = (
        list(rt.fleet.events)
        if is_owner
        else [ev for ev in rt.fleet.events if ev.get("account_id") in own_aids]
    )
    visible_accounts = build_visible_accounts(accounts, is_owner)

    summary_payload: dict[str, Any] = {
        "total": len(accounts),
        "running": running,
        "waiting": waiting,
        "issues": issues,
        "spares_ready": spares_ready,
    }
    if is_owner:
        summary_payload["total_tab_ram_mb"] = total_tab_ram
        summary_payload["avg_tab_ram_mb"] = avg_tab_ram
        summary_payload["billing_pending_count"] = billing_repo.count_pending_orders()

    trade_status = rt.trade_hub.get_status(user["id"]) if user else None
    if trade_status and not is_owner:
        trade_status = {
            **trade_status,
            "installed_places": [
                pid for pid in (trade_status.get("installed_places") or []) if not is_owner_only_place(pid)
            ],
        }

    return {
        "user": public_user(user),
        "host": rt.fleet.host_metrics() if is_owner else None,
        "remote_nodes": rt.fleet.get_online_remote_nodes() if is_owner else [],
        "summary": summary_payload,
        "trackstats": trackstats,
        "accounts": visible_accounts,
        "games": games_list,
        "vaults": (
            vaults_list
            if is_owner
            else [{k: v for k, v in vrow.items() if k != "script_id"} for vrow in vaults_list]
        ),
        "scripts": scripts_list,
        "profiles": (
            profiles_raw
            if is_owner
            else [
                {"id": p["id"], "name": p["name"], "place_id": p["place_id"]}
                for p in profiles_raw
            ]
        ),
        "proxies": visible_proxies,
        "smartproxy": smartproxy_summary,
        "game_settings": redact_owner_only_settings(game_settings, is_owner),
        "vault_game_settings": (
            vault_game_settings
            if is_owner
            else {k: redact_owner_only_settings(v, False) for k, v in vault_game_settings.items()}
        ),
        "game_settings_defaults": redact_owner_only_settings(db.DEFAULT_GAME_SETTINGS, is_owner),
        "trade": trade_status,
        "events": visible_events,
    }
