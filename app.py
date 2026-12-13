"""NaathFarm — Single-Node Headless Roblox Fleet Dashboard (FastAPI + WebSocket)."""

import asyncio
from contextlib import asynccontextmanager
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import random
from typing import Any
import urllib.request
import zipfile

from fastapi import FastAPI, Header, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import secrets

from config import (
    DATA_DIR,
    IS_WINDOWS,
    ROVE_LINUX_URL,
    ROVE_RELEASE_TAG,
    ROVE_WINDOWS_ZIP_URL,
    STATIC_DIR,
    detect_naath_engine_binary,
    detect_rove_binary,
    ensure_dirs,
    lock_file_permissions,
)
import db
from proxy_bridge import expand_gateway_template, mask_proxy_display, parse_proxy_url, test_proxy_health
import urnetwork
from vault import CookieVault
from worker import FleetManager

ensure_dirs()
db.init_db()
vault = CookieVault()


def _load_or_create_ingest_token() -> str:
    env_tok = os.environ.get("NAATH_INGEST_TOKEN", "").strip()
    if env_tok:
        return env_tok
    tok_path = DATA_DIR / ".ingest.token"
    if tok_path.is_file():
        tok = tok_path.read_text(encoding="utf-8").strip()
        if len(tok) >= 16:
            return tok
    tok = "nf_" + secrets.token_urlsafe(24)
    tok_path.write_text(tok + "\n", encoding="utf-8")
    lock_file_permissions(tok_path)
    return tok


def _load_or_create_owner_key() -> str:
    env_key = os.environ.get("NAATH_OWNER_KEY", "").strip()
    if env_key:
        return env_key
    key_path = DATA_DIR / ".owner.key"
    if key_path.is_file():
        k = key_path.read_text(encoding="utf-8").strip()
        if len(k) >= 12:
            return k
    k = "nf_owner_" + secrets.token_urlsafe(18)
    key_path.write_text(k + "\n", encoding="utf-8")
    lock_file_permissions(key_path)
    return k


INGEST_TOKEN = _load_or_create_ingest_token()
OWNER_KEY = _load_or_create_owner_key()
OWNER_COOKIE_NAME = "nf_owner_session"
OWNER_SESSION_TOKEN = hmac.new(
    OWNER_KEY.encode("utf-8"), b"naathfarm-owner-v1", hashlib.sha256
).hexdigest()
LOCAL_PORT = int(os.environ.get("ROVE_PANEL_PORT", "8080"))
fleet = FleetManager(vault, ingest_token=INGEST_TOKEN, local_port=LOCAL_PORT)


def _is_owner_request(request: Request) -> bool:
    cookie_val = request.cookies.get(OWNER_COOKIE_NAME, "")
    if cookie_val and hmac.compare_digest(cookie_val, OWNER_SESSION_TOKEN):
        return True
    hdr = request.headers.get("X-Owner-Key", "").strip()
    if hdr and hmac.compare_digest(hdr, OWNER_KEY):
        return True
    return False


def _require_owner(request: Request) -> None:
    if not _is_owner_request(request):
        raise HTTPException(
            status_code=403,
            detail="Akses ditolak: hanya Owner yang bisa menambah/mengubah daftar Game.",
        )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await fleet.start_background_tasks()
    try:
        yield
    finally:
        await fleet.shutdown()


app = FastAPI(title="NaathFarm", version="1.0.0", lifespan=lifespan)


@app.middleware("http")
async def _no_cache_static(request, call_next):
    resp = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return resp


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ---------- Pydantic Schemas ----------

class AccountCreate(BaseModel):
    label: str = Field(min_length=1, max_length=64)
    group_name: str = Field(default="Default", max_length=40)
    vault_id: int | None = None
    cookie: str = Field(min_length=5)
    is_spare: bool = False


class AccountBulkImport(BaseModel):
    raw_lines: str
    group_name: str = Field(default="Default", max_length=40)
    vault_id: int | None = None
    is_spare: bool = False


class AccountPatch(BaseModel):
    label: str | None = None
    group_name: str | None = None
    vault_id: int | None = None
    is_spare: bool | None = None


class GamePayload(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    place_id: int = Field(default=0, ge=0)
    accent: str = Field(default="#10b981", max_length=16)
    mode: str = Field(default="universal", max_length=24)
    default_profile_id: int | None = None
    notes: str = Field(default="", max_length=200)
    enabled: bool = True
    create_profile: bool = True


class GameTogglePayload(BaseModel):
    enabled: bool


class OwnerLoginPayload(BaseModel):
    owner_key: str = Field(min_length=1, max_length=200)


class VaultPayload(BaseModel):
    name: str = Field(min_length=1, max_length=48)
    game_id: int | None = None
    color: str = Field(default="#10b981", max_length=16)
    proxy_group: str = Field(default="Default", max_length=40)
    proxy_mode: str = Field(default="smart", max_length=20)
    proxy_countries: list[str] = Field(default_factory=list)
    notes: str = Field(default="", max_length=200)


class CookieCheckRequest(BaseModel):
    vault_id: int | None = None


class ScriptPayload(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=240)
    code: str = Field(min_length=1)


class ProfilePayload(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    place_id: int = Field(ge=1)
    job_id: str = ""
    script_id: int | None = None
    session_seconds: int = Field(default=3600, ge=10, le=86400)
    afk: bool = True
    afk_fps: int = Field(default=2, ge=2, le=30)
    no_physics: bool = True
    no_game_scripts: bool = False
    lua_memory_mib: int = Field(default=16, ge=8, le=1536)
    stagger_seconds: float = Field(default=2.5, ge=0.0, le=60.0)
    auto_restart: bool = True
    auto_swap: bool = True
    use_tmpfs: bool = True


class ProxyBulkImport(BaseModel):
    raw_lines: str
    group_name: str = Field(default="Default", max_length=40)
    pool_type: str = Field(default="custom", max_length=16)
    country: str = Field(default="", max_length=8)


class ProxyToggle(BaseModel):
    enabled: bool


class ProxyTestRequest(BaseModel):
    proxy_ids: list[int] | None = None
    pool_type: str | None = None


class ProxySpreadRequest(BaseModel):
    vault_id: int | None = None


class UrConnectPayload(BaseModel):
    api_key: str = ""
    auth_code: str = ""


class UrProvisionPayload(BaseModel):
    countries: list[str] = Field(default_factory=lambda: ["AUTO"])
    count_per_country: int = Field(default=1, ge=1, le=20)
    protocol: str = Field(default="socks5h", max_length=16)
    residential_only: bool = True
    unique_exit: bool = True


class PremiumGatewayPayload(BaseModel):
    provider_name: str = Field(default="Residential Gateway", max_length=64)
    template_url: str = Field(default="", max_length=500)
    default_country: str = Field(default="SG", max_length=8)
    session_ttl_min: int = Field(default=60, ge=10, le=1440)
    quota_gb: float = Field(default=0.0, ge=0.0, le=100000.0)
    cost_per_gb: float = Field(default=0.70, ge=0.0, le=50.0)
    depletion_mode: str = Field(default="fallback_standard", max_length=24)


class PremiumTopupPayload(BaseModel):
    add_gb: float = Field(ge=0.0, le=100000.0)
    reset_used: bool = False


class PremiumFallbackPayload(BaseModel):
    depletion_mode: str = Field(default="fallback_standard", max_length=24)


class FleetStartRequest(BaseModel):
    profile_id: int
    account_ids: list[int] | None = None
    group_name: str | None = None
    vault_id: int | None = None
    dry_run: bool = False
    target: str = Field(default="local")  # "local" | "remote" | "naath-engine" | "auto"


class BenchNaathRequest(BaseModel):
    sessions: int = Field(default=1200, ge=10, le=5000)
    seconds: int = Field(default=4, ge=2, le=30)


class DemoSpawnRequest(BaseModel):
    count: int = Field(default=48, ge=1, le=300)
    group_name: str = Field(default="Demo Fleet", max_length=40)
    auto_start: bool = True


class RemoteTabUpdate(BaseModel):
    account_id: int | None = None
    label: str = Field(min_length=1, max_length=64)
    group_name: str = Field(default="Colab", max_length=40)
    status: str = Field(default="running")
    primary: str | None = None
    secondary: str | None = None
    activity: str | None = None
    extra: dict[str, Any] | None = None
    ram_mb: float | None = None
    cpu_pct: float | None = None
    uptime_sec: int | None = None
    last_error: str | None = None
    logs: list[str] = Field(default_factory=list)


class RemotePushPayload(BaseModel):
    node_name: str = Field(default="Google Colab", max_length=64)
    cpus: int = 0
    ram_used_gb: float = 0.0
    ram_total_gb: float = 0.0
    active_tabs: int = 0
    tabs: list[RemoteTabUpdate] = Field(default_factory=list)
    event_message: str | None = None
    event_level: str = "info"


# ---------- Helpers ----------

import time

# Rolling TrackStats baseline history per account for 1h / 24h Gains & Gems/h
_TRACK_HISTORY: dict[int, list[tuple[float, int, int, int, int]]] = {}


def _record_track_point(aid: int, gems: int, story: int, best_wave: int, mythic_plus: int) -> None:
    now = time.time()
    hist = _TRACK_HISTORY.setdefault(aid, [])
    if not hist or (now - hist[-1][0]) >= 30.0:
        hist.append((now, gems, story, best_wave, mythic_plus))
        cutoff = now - 86400.0
        while len(hist) > 2 and hist[0][0] < cutoff:
            hist.pop(0)


def _compute_gain(aid: int, cur_gems: int, cur_story: int, cur_wave: int, cur_mythic: int, window_sec: float) -> tuple[int, int, int, int, float]:
    hist = _TRACK_HISTORY.get(aid)
    if not hist:
        return 0, 0, 0, 0, 0.0
    now = time.time()
    target_ts = now - window_sec
    base = hist[0]
    for pt in hist:
        if pt[0] <= target_ts:
            base = pt
        else:
            break
    elapsed_h = max(1.0 / 3600.0, (now - base[0]) / 3600.0)
    dg = max(0, cur_gems - base[1])
    ds = max(0, cur_story - base[2])
    dw = max(0, cur_wave - base[3])
    dm = max(0, cur_mythic - base[4])
    gph = dg / elapsed_h if (now - base[0]) >= 15.0 else 0.0
    return dg, ds, dw, dm, gph


def build_state_snapshot() -> dict[str, Any]:
    accounts = db.list_accounts()
    running = sum(1 for a in accounts if a["status"] == "running")
    waiting = sum(1 for a in accounts if a["status"] in ("waiting", "joining"))
    issues = sum(1 for a in accounts if a["status"] == "issue")
    spares_ready = sum(1 for a in accounts if a["is_spare"] and a["status"] in ("idle", "stopped"))
    total_tab_ram = round(sum(a["ram_mb"] for a in accounts if a["status"] in ("running", "joining")), 1)
    avg_tab_ram = round(total_tab_ram / running, 1) if running > 0 else 0.0

    total_gems = 0
    total_ore = 0
    total_kills = 0
    total_battles = 0
    total_power = 0
    total_mythic_plus = 0
    story_sum = 0
    story_cnt = 0
    best_story = 0
    best_wave_sum = 0
    best_wave_cnt = 0
    max_best_wave = 0
    level_sum = 0
    level_cnt = 0
    best_level = 0
    gain_1h = {"gems": 0, "story": 0, "wave": 0, "mythic": 0}
    gain_24h = {"gems": 0, "story": 0, "wave": 0, "mythic": 0}
    gph_sum = 0.0
    gph_cnt = 0
    best_gph = 0.0

    # Aggregated Game Windows catalogs (Heroes, Gear, Pets, Currencies)
    RARITY_ORDER = {"Divine": 0, "Secret": 1, "Mythic": 2, "Legendary": 3, "Epic": 4, "Rare": 5, "Uncommon": 6, "Common": 7, "No rarity": 8}
    heroes_agg: dict[str, dict[str, Any]] = {}
    gear_agg: dict[str, dict[str, Any]] = {}
    pets_agg: dict[str, dict[str, Any]] = {}
    curr_agg: dict[str, dict[str, Any]] = {}
    rarity_holders: dict[str, set[int]] = {r: set() for r in ("Divine", "Secret", "Mythic", "Legendary", "Epic", "Rare")}

    def _acc_entry(bucket: dict[str, dict[str, Any]], key: str, name: str, rarity: str, kind: str, qty: int, aid: int, label: str) -> None:
        if qty <= 0:
            return
        row = bucket.get(key)
        if row is None:
            row = {"id": key, "name": name, "rarity": rarity, "kind": kind, "total": 0, "holders": []}
            bucket[key] = row
        row["total"] += qty
        if aid not in row["holders"]:
            row["holders"].append(aid)

    for a in accounts:
        ex = a.get("extra") if isinstance(a.get("extra"), dict) else {}
        if not ex:
            continue
        aid = a["id"]
        label = a["label"]
        gems_v = max(0, int(ex.get("gems") or 0))
        ore_v = max(0, int(ex.get("ore") or 0))
        kills_v = max(0, int(ex.get("kills") or 0))
        battles_v = max(0, int(ex.get("battles") or 0))
        power_v = max(0, int(ex.get("power") or 0))
        wave_v = max(0, int(ex.get("best_wave") or ex.get("wave") or 0))
        story_v = max(0, int(ex.get("story") or 0))
        lvl_v = max(0, int(ex.get("level") or 0))
        mythic_v = max(0, int(ex.get("mythic_plus") or 0))

        _record_track_point(aid, gems_v, story_v, wave_v, mythic_v)
        g1 = _compute_gain(aid, gems_v, story_v, wave_v, mythic_v, 3600.0)
        g24 = _compute_gain(aid, gems_v, story_v, wave_v, mythic_v, 86400.0)
        gain_1h["gems"] += g1[0]
        gain_1h["story"] += g1[1]
        gain_1h["wave"] += g1[2]
        gain_1h["mythic"] += g1[3]
        gain_24h["gems"] += g24[0]
        gain_24h["story"] += g24[1]
        gain_24h["wave"] += g24[2]
        gain_24h["mythic"] += g24[3]
        if g1[4] > 0:
            gph_sum += g1[4]
            gph_cnt += 1
            best_gph = max(best_gph, g1[4])

        total_gems += gems_v
        total_ore += ore_v
        total_kills += kills_v
        total_battles += battles_v
        total_power += power_v
        total_mythic_plus += mythic_v
        if story_v > 0:
            story_sum += story_v
            story_cnt += 1
            best_story = max(best_story, story_v)
        if wave_v > 0:
            best_wave_sum += wave_v
            best_wave_cnt += 1
            max_best_wave = max(max_best_wave, wave_v)
        if lvl_v > 0:
            level_sum += lvl_v
            level_cnt += 1
            best_level = max(best_level, lvl_v)

        if gems_v > 0:
            _acc_entry(curr_agg, "currency:gems", "Gems", "No rarity", "Currency", gems_v, aid, label)

        for h in ex.get("heroes") or []:
            if not isinstance(h, dict):
                continue
            hid = str(h.get("id") or h.get("name") or "")
            hname = str(h.get("name") or hid)
            hrar = str(h.get("rarity") or "Rare")
            hcnt = int(h.get("count") or 1)
            if hid:
                _acc_entry(heroes_agg, f"hero:{hid}", hname, hrar, "Hero", hcnt, aid, label)
                if hrar in rarity_holders:
                    rarity_holders[hrar].add(aid)

        for g in ex.get("gear") or []:
            if not isinstance(g, dict):
                continue
            gid = str(g.get("id") or g.get("name") or "")
            gname = str(g.get("name") or gid)
            grar = str(g.get("rarity") or "Legendary")
            gcnt = int(g.get("count") or 1)
            if gid:
                _acc_entry(gear_agg, f"gear:{gid}", gname, grar, "Gear", gcnt, aid, label)

        for p in ex.get("pets") or []:
            if not isinstance(p, dict):
                continue
            pid = str(p.get("id") or p.get("name") or "")
            pname = str(p.get("name") or pid)
            prar = str(p.get("rarity") or "Epic")
            pcnt = int(p.get("count") or 1)
            if pid:
                _acc_entry(pets_agg, f"pet:{pid}", pname, prar, "Pet", pcnt, aid, label)

        it_map = ex.get("items")
        if isinstance(it_map, dict):
            for k, v in it_map.items():
                try:
                    iv = int(v)
                except (TypeError, ValueError):
                    continue
                if iv > 0:
                    _acc_entry(curr_agg, f"item:{k.lower()}", str(k), "No rarity", "Currency", iv, aid, label)

    def _finalize(bucket: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for row in bucket.values():
            out.append({**row, "accounts": len(row["holders"])})
        out.sort(key=lambda x: (RARITY_ORDER.get(x["rarity"], 9), -x["total"], x["name"]))
        return out

    heroes_list = _finalize(heroes_agg)
    gear_list = _finalize(gear_agg)
    pets_list = _finalize(pets_agg)
    curr_list = _finalize(curr_agg)
    all_items = sorted(
        heroes_list + gear_list + pets_list + curr_list,
        key=lambda x: (-x["total"], x["name"]),
    )

    acc_denom = max(1, len(accounts))
    rarity_dist = [
        {
            "rarity": r,
            "accounts": len(rarity_holders[r]),
            "pct": round(len(rarity_holders[r]) * 100.0 / acc_denom),
        }
        for r in ("Divine", "Secret", "Mythic", "Legendary", "Epic", "Rare")
        if len(rarity_holders[r]) > 0 or r in ("Secret", "Mythic", "Legendary", "Epic", "Rare")
    ]

    proxies_list = db.list_proxies(include_secret=False)
    ur_cfg = db.get_provider_config("urnetwork")
    smart_proxies = [p for p in proxies_list if p.get("pool_type") == "smart"]
    custom_proxies = [p for p in proxies_list if p.get("pool_type") != "smart"]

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
                "count": len(plist),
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

    prem_cfg = db.get_provider_config("premium_gateway")
    prem_meta = (prem_cfg or {}).get("meta") or {}
    prem_bytes = int(prem_meta.get("bytes_used") or 0)
    prem_used_gb = round(prem_bytes / 1_000_000_000.0, 4)
    prem_quota_gb = float(prem_meta.get("quota_gb") or 0.0)
    prem_left_gb = round(max(0.0, prem_quota_gb - prem_used_gb), 3) if prem_quota_gb > 0 else 0.0
    prem_accounts = sum(1 for a in accounts if a.get("vault_proxy_mode") == "premium")
    prem_running = sum(1 for a in accounts if a.get("vault_proxy_mode") == "premium" and a["status"] == "running")

    smartproxy_summary = {
        "bridge_port": fleet.proxy_bridge.port,
        "smart_count": len(smart_proxies),
        "smart_enabled": sum(1 for p in smart_proxies if p["enabled"]),
        "custom_count": len(custom_proxies),
        "healthy_count": sum(1 for p in proxies_list if p["enabled"] and p.get("health") in ("healthy", "untested")),
        "accounts_assigned": sum(1 for a in accounts if a.get("assigned_proxy_id") or a.get("vault_proxy_mode") == "premium"),
        "total_bytes": sum(int(p.get("bytes_used") or 0) for p in proxies_list) + prem_bytes,
        "urnetwork_connected": ur_cfg is not None,
        "urnetwork_meta": (ur_cfg or {}).get("meta", {}),
        "countries": countries_summary,
        "premium": {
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
        },
    }

    return {
        "host": fleet.host_metrics(),
        "remote_nodes": fleet.get_online_remote_nodes(),
        "summary": {
            "total": len(accounts),
            "running": running,
            "waiting": waiting,
            "issues": issues,
            "spares_ready": spares_ready,
            "total_tab_ram_mb": total_tab_ram,
            "avg_tab_ram_mb": avg_tab_ram,
        },
        "trackstats": {
            "accounts": len(accounts),
            "running": running,
            "total_gems": total_gems,
            "total_ore": total_ore,
            "total_kills": total_kills,
            "total_battles": total_battles,
            "total_power": total_power,
            "total_mythic_plus": total_mythic_plus,
            "avg_story": round(story_sum / story_cnt) if story_cnt > 0 else 0,
            "best_story": best_story,
            "avg_best_wave": round(best_wave_sum / best_wave_cnt, 1) if best_wave_cnt > 0 else 0,
            "max_best_wave": max_best_wave,
            "avg_level": round(level_sum / level_cnt, 1) if level_cnt > 0 else 0,
            "best_level": best_level,
            "gems_per_hour": round(gph_sum / gph_cnt) if gph_cnt > 0 else 0,
            "best_gems_per_hour": round(best_gph),
            "gains": {"1h": gain_1h, "24h": gain_24h},
            "heroes": heroes_list,
            "heroes_held_total": sum(h["total"] for h in heroes_list),
            "gear": gear_list,
            "pets": pets_list,
            "currencies": curr_list,
            "rarity_dist": rarity_dist,
            "all_items": all_items,
            "items": [{"name": c["name"], "total": c["total"], "holders": c["accounts"]} for c in curr_list],
        },
        "accounts": accounts,
        "games": db.list_games(),
        "vaults": db.list_vaults(),
        "scripts": db.list_scripts(),
        "profiles": db.list_profiles(),
        "proxies": proxies_list,
        "smartproxy": smartproxy_summary,
        "game_settings": db.get_game_settings(),
        "events": list(fleet.events),
    }


# ---------- Routes ----------

@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/state")
async def get_state():
    return build_state_snapshot()


@app.post("/api/accounts")
async def create_account(payload: AccountCreate):
    enc = vault.encrypt(payload.cookie)
    fp = vault.fingerprint(payload.cookie)
    aid = db.add_account(
        label=payload.label.strip(),
        group_name=payload.group_name.strip() or "Default",
        encrypted_cookie=enc,
        cookie_fp=fp,
        is_spare=payload.is_spare,
        vault_id=payload.vault_id,
    )
    fleet.push_event("info", f"Akun '{payload.label}' ditambahkan (AES-256-GCM terenkripsi).", aid)
    return {"id": aid, "cookie_fp": fp}


def parse_account_line(raw_line: str, auto_index: int) -> tuple[str, str] | None:
    """Parse flexible formats: `cookie`, `usn:cookie`, `usn:pw:cookie`, or `usn|pw|cookie`."""
    line = raw_line.strip()
    if not line or line.startswith("#"):
        return None

    # 1. Exact Roblox warning cookie marker (handles `cookie`, `usn:cookie`, `usn:pw:cookie`, etc.)
    marker = "_|WARNING:"
    if marker in line:
        idx = line.index(marker)
        cookie = line[idx:].strip()
        prefix = line[:idx].rstrip(":|;,\t ")
        if not prefix:
            label = f"acc_{auto_index:03d}"
        else:
            # First segment before :, |, or ; is the username (password is discarded!)
            sep = ":" if ":" in prefix else ("|" if "|" in prefix else (";" if ";" in prefix else None))
            label = prefix.split(sep, 1)[0].strip() if sep else prefix.strip()
            if not label:
                label = f"acc_{auto_index:03d}"
        return label[:64], cookie

    # 2. Cookie without `_|WARNING:` marker: support `cookie`, `usn:cookie`, `usn:pw:cookie`
    sep = ":" if ":" in line else ("|" if "|" in line else (";" if ";" in line else None))
    if sep:
        parts = [p.strip() for p in line.split(sep) if p.strip()]
        if len(parts) == 1:
            return f"acc_{auto_index:03d}", parts[0]
        if len(parts) == 2:
            return parts[0][:64], parts[1]
        # 3+ parts (e.g. usn:pw:cookie) -> first is username, last is cookie, middle password ignored
        return parts[0][:64], parts[-1]

    if len(line) < 8:
        return None
    return f"acc_{auto_index:03d}", line


@app.post("/api/accounts/bulk")
async def bulk_import_accounts(payload: AccountBulkImport):
    added = 0
    existing_count = len(db.list_accounts())
    for raw in payload.raw_lines.splitlines():
        parsed = parse_account_line(raw, existing_count + added + 1)
        if not parsed:
            continue
        label, cookie = parsed
        if len(cookie) < 5:
            continue

        enc = vault.encrypt(cookie)
        fp = vault.fingerprint(cookie)
        db.add_account(
            label=label,
            group_name=payload.group_name.strip() or "Default",
            encrypted_cookie=enc,
            cookie_fp=fp,
            is_spare=payload.is_spare,
            vault_id=payload.vault_id,
        )
        added += 1

    if added == 0:
        raise HTTPException(status_code=400, detail="Tidak ada baris cookie valid yang ditemukan.")
    fleet.push_event("success", f"Berhasil import {added} akun (terenkripsi AES-256-GCM).")
    return {"added": added}


@app.patch("/api/accounts/{account_id}")
async def patch_account(account_id: int, payload: AccountPatch):
    ok = False
    if payload.vault_id is not None:
        ok = db.move_account_to_vault(account_id, payload.vault_id) or ok
    if payload.label is not None or payload.group_name is not None or payload.is_spare is not None:
        ok = (
            db.update_account_meta(
                account_id,
                label=payload.label.strip() if payload.label else None,
                group_name=payload.group_name.strip() if payload.group_name else None,
                is_spare=payload.is_spare,
            )
            or ok
        )
    if not ok:
        raise HTTPException(status_code=404, detail="Akun tidak ditemukan")
    return {"ok": True}


@app.post("/api/accounts/check")
async def check_vault_cookies(payload: CookieCheckRequest | None = None):
    """Validate stored non-demo cookies (all vaults or a single vault_id)."""
    vid = payload.vault_id if payload else None
    return await fleet.check_all_cookies(vault_id=vid)


@app.delete("/api/accounts/issues")
async def remove_issue_accounts(vault_id: int | None = None):
    """Delete accounts currently flagged with status='issue' (optionally scoped to one vault)."""
    removed = 0
    for acc in db.list_accounts():
        if acc["status"] == "issue" and (vault_id is None or acc.get("vault_id") == vault_id):
            await fleet.stop_account(acc["id"], silent=True)
            if db.delete_account(acc["id"]):
                removed += 1
    fleet.push_event("info", f"Menghapus {removed} akun bermasalah dari Vault.")
    return {"removed": removed}


# ---------- Owner Auth & Games / Multi-Vault Endpoints ----------

@app.get("/api/auth/me")
async def get_auth_me(request: Request):
    is_owner = _is_owner_request(request)
    return {
        "is_owner": is_owner,
        "role": "owner" if is_owner else "user",
        "key_file": "data/.owner.key",
    }


@app.post("/api/auth/owner-login")
async def owner_login(payload: OwnerLoginPayload, response: Response):
    if not hmac.compare_digest(payload.owner_key.strip(), OWNER_KEY):
        raise HTTPException(status_code=403, detail="Owner Key salah.")
    response.set_cookie(
        key=OWNER_COOKIE_NAME,
        value=OWNER_SESSION_TOKEN,
        httponly=True,
        samesite="lax",
        max_age=86400 * 30,
        path="/",
    )
    fleet.push_event("info", "Owner Mode dibuka (Game Catalog unlocked).")
    return {"ok": True, "is_owner": True, "role": "owner"}


@app.post("/api/auth/owner-logout")
async def owner_logout(response: Response):
    response.delete_cookie(key=OWNER_COOKIE_NAME, path="/")
    return {"ok": True, "is_owner": False, "role": "user"}


@app.get("/api/admin/games")
async def list_admin_games(request: Request):
    _require_owner(request)
    return {"games": db.list_games(include_disabled=True)}


@app.post("/api/games")
async def create_game_api(payload: GamePayload, request: Request):
    _require_owner(request)
    try:
        prof_id = payload.default_profile_id
        if prof_id is None and payload.create_profile and payload.place_id > 0:
            scripts = db.list_scripts()
            sid = scripts[0]["id"] if scripts else None
            try:
                prof_id = db.save_profile(
                    {
                        "name": f"{payload.name.strip()} (Ultra-Low RAM)",
                        "place_id": payload.place_id,
                        "job_id": "",
                        "script_id": sid,
                        "session_seconds": 86400,
                        "afk": True,
                        "afk_fps": 2,
                        "no_physics": True,
                        "no_game_scripts": False,
                        "lua_memory_mib": 64,
                        "stagger_seconds": 2.0,
                        "auto_restart": True,
                        "auto_swap": True,
                        "use_tmpfs": True,
                    }
                )
            except Exception:
                prof_id = None
        gid = db.save_game(
            name=payload.name,
            place_id=payload.place_id,
            accent=payload.accent,
            mode=payload.mode,
            default_profile_id=prof_id,
            notes=payload.notes,
            enabled=payload.enabled,
        )
        fleet.push_event("success", f"[Owner] Game '{payload.name}' (Place {payload.place_id}) ditambahkan ke katalog.")
        return {"id": gid, "profile_id": prof_id}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.put("/api/games/{game_id}")
async def update_game_api(game_id: int, payload: GamePayload, request: Request):
    _require_owner(request)
    existing = db.get_game(game_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Game tidak ditemukan")
    prof_id = payload.default_profile_id if payload.default_profile_id is not None else existing.get("default_profile_id")
    db.save_game(
        name=payload.name,
        place_id=payload.place_id,
        accent=payload.accent,
        mode=payload.mode,
        default_profile_id=prof_id,
        notes=payload.notes,
        enabled=payload.enabled,
        game_id=game_id,
    )
    fleet.push_event("info", f"[Owner] Game '{payload.name}' diperbarui.")
    return {"ok": True}


@app.patch("/api/games/{game_id}/toggle")
async def toggle_game_api(game_id: int, payload: GameTogglePayload, request: Request):
    _require_owner(request)
    if not db.set_game_enabled(game_id, payload.enabled):
        raise HTTPException(status_code=404, detail="Game tidak ditemukan")
    fleet.push_event("info", f"[Owner] Game #{game_id} {'ditampilkan' if payload.enabled else 'disembunyikan'} dari user.")
    return {"ok": True, "enabled": payload.enabled}


@app.delete("/api/games/{game_id}")
async def delete_game_api(game_id: int, request: Request):
    _require_owner(request)
    if not db.delete_game(game_id):
        raise HTTPException(status_code=404, detail="Game tidak ditemukan")
    fleet.push_event("info", f"[Owner] Game #{game_id} dihapus dari katalog.")
    return {"ok": True}


@app.post("/api/vaults")
async def create_vault_api(payload: VaultPayload):
    try:
        vid = db.save_vault(
            name=payload.name,
            game_id=payload.game_id,
            color=payload.color,
            proxy_group=payload.proxy_group,
            proxy_mode=payload.proxy_mode,
            proxy_countries=payload.proxy_countries,
            notes=payload.notes,
        )
        fleet.push_event("success", f"Vault baru '{payload.name}' dibuat ({payload.proxy_mode} proxy).")
        return {"id": vid}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.put("/api/vaults/{vault_id}")
async def update_vault_api(vault_id: int, payload: VaultPayload):
    if not db.get_vault(vault_id):
        raise HTTPException(status_code=404, detail="Vault tidak ditemukan")
    try:
        db.save_vault(
            name=payload.name,
            game_id=payload.game_id,
            color=payload.color,
            proxy_group=payload.proxy_group,
            proxy_mode=payload.proxy_mode,
            proxy_countries=payload.proxy_countries,
            notes=payload.notes,
            vault_id=vault_id,
        )
        return {"ok": True}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/vaults/{vault_id}")
async def delete_vault_api(vault_id: int, delete_accounts: bool = False):
    vaults = db.list_vaults()
    if len(vaults) <= 1:
        raise HTTPException(status_code=400, detail="Minimal harus tersisa 1 Vault.")
    if not db.delete_vault(vault_id, delete_accounts_inside=delete_accounts):
        raise HTTPException(status_code=404, detail="Vault tidak ditemukan")
    fleet.push_event("info", f"Vault #{vault_id} dihapus.")
    return {"ok": True}


@app.delete("/api/accounts/{account_id}")
async def remove_account(account_id: int):
    await fleet.stop_account(account_id, silent=True)
    ok = db.delete_account(account_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Akun tidak ditemukan")
    return {"ok": True}


@app.post("/api/accounts/{account_id}/stop")
async def stop_single_account(account_id: int):
    if account_id in fleet._remote_account_ids or fleet.has_online_remote_node():
        fleet.enqueue_remote_stop(account_id)
    await fleet.stop_account(account_id)
    return {"ok": True}


@app.post("/api/accounts/{account_id}/restart")
async def restart_single_account(account_id: int):
    acc = db.get_account_with_secret(account_id)
    if not acc:
        raise HTTPException(status_code=404, detail="Akun tidak ditemukan")
    profile_id = acc.get("profile_id")
    if not profile_id:
        profiles = db.list_profiles()
        if not profiles:
            raise HTTPException(status_code=400, detail="Belum ada Launch Profile.")
        profile_id = profiles[0]["id"]
    dry_run = bool(acc.get("is_demo"))
    if not dry_run and fleet.has_online_remote_node() and (
        account_id in fleet._remote_account_ids or detect_rove_binary() is None
    ):
        fleet.enqueue_remote_stop(account_id)
        fleet.enqueue_remote_launch([account_id], profile_id)
        return {"ok": True, "target": "remote"}
    if not dry_run and (account_id in fleet._naath_account_ids or detect_rove_binary() is None) and detect_naath_engine_binary() is not None:
        await fleet.launch_naath_engine_fleet([account_id], profile_id)
        return {"ok": True, "target": "naath-engine"}
    if not dry_run and detect_rove_binary() is None:
        raise HTTPException(status_code=400, detail="Binary 'rove' / 'naath-engine' lokal belum tersedia & belum ada Colab Node online.")
    await fleet.start_single(account_id, profile_id, dry_run=dry_run)
    fleet.push_event("info", f"Restart tab {acc['label']}.", account_id)
    return {"ok": True, "target": "local"}


@app.get("/api/accounts/{account_id}/logs")
async def get_account_logs(account_id: int):
    acc = db.get_account_with_secret(account_id)
    if not acc:
        raise HTTPException(status_code=404, detail="Akun tidak ditemukan")
    return {
        "account_id": account_id,
        "label": acc["label"],
        "status": acc["status"],
        "last_error": acc["last_error"],
        "logs": fleet.get_logs(account_id),
    }


@app.post("/api/scripts")
async def create_script(payload: ScriptPayload):
    try:
        sid = db.save_script(payload.name.strip(), payload.description.strip(), payload.code)
        fleet.push_event("info", f"Skrip '{payload.name}' disimpan.")
        return {"id": sid}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.put("/api/scripts/{script_id}")
async def update_script(script_id: int, payload: ScriptPayload):
    if not db.get_script(script_id):
        raise HTTPException(status_code=404, detail="Skrip tidak ditemukan")
    db.save_script(payload.name.strip(), payload.description.strip(), payload.code, script_id=script_id)
    fleet.push_event("info", f"Skrip '{payload.name}' diperbarui.")
    return {"ok": True}


@app.delete("/api/scripts/{script_id}")
async def remove_script(script_id: int):
    if not db.delete_script(script_id):
        raise HTTPException(status_code=404, detail="Skrip tidak ditemukan")
    return {"ok": True}


@app.post("/api/profiles")
async def create_profile(payload: ProfilePayload):
    try:
        pid = db.save_profile(payload.model_dump())
        fleet.push_event("info", f"Profile '{payload.name}' dibuat.")
        return {"id": pid}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.put("/api/profiles/{profile_id}")
async def update_profile(profile_id: int, payload: ProfilePayload):
    if not db.get_profile(profile_id):
        raise HTTPException(status_code=404, detail="Profile tidak ditemukan")
    db.save_profile(payload.model_dump(), profile_id=profile_id)
    fleet.push_event("info", f"Profile '{payload.name}' diperbarui.")
    return {"ok": True}


@app.delete("/api/profiles/{profile_id}")
async def remove_profile(profile_id: int):
    if not db.delete_profile(profile_id):
        raise HTTPException(status_code=404, detail="Profile tidak ditemukan")
    return {"ok": True}


def normalize_proxy_line(raw: str) -> tuple[str, str, str] | None:
    """Parse flexible proxy formats: socks5h://, socks5://, https://<token>.<host>:<port> (URnetwork), http://, ip:port:user:pass."""
    s = raw.strip()
    if not s or s.startswith("#"):
        return None
    try:
        parsed = parse_proxy_url(s)
        display, proto = mask_proxy_display(parsed["url"])
        return display, parsed["url"], proto
    except Exception:
        return None


@app.post("/api/proxies/bulk")
async def bulk_import_proxies(payload: ProxyBulkImport, request: Request):
    pool_type = "smart" if payload.pool_type == "smart" else "custom"
    if pool_type == "smart":
        _require_owner(request)
    added = 0
    for raw in payload.raw_lines.splitlines():
        parsed = normalize_proxy_line(raw)
        if not parsed:
            continue
        display, url, proto = parsed
        db.add_proxy(
            display=display,
            encrypted_url=vault.encrypt(url),
            group_name=payload.group_name.strip() or ("SmartPool" if pool_type == "smart" else "Default"),
            pool_type=pool_type,
            protocol=proto,
            country=payload.country.strip().upper(),
        )
        added += 1
    if added == 0:
        raise HTTPException(
            status_code=400,
            detail="Format proxy tidak dikenali. Gunakan socks5h://token:x@host:port, https://token.host:port, http://user:pass@ip:port, atau ip:port:user:pass.",
        )
    label = "Smart Proxy Pool" if pool_type == "smart" else "My Proxies"
    fleet.push_event("success", f"Berhasil import {added} proxy ke {label} (AES-256-GCM).")
    return {"added": added, "pool_type": pool_type}


@app.post("/api/proxies/test")
async def test_proxies_api(payload: ProxyTestRequest | None = None):
    pids = payload.proxy_ids if payload else None
    ptype = payload.pool_type if payload else None
    return await fleet.test_proxies(proxy_ids=pids, pool_type=ptype)


@app.post("/api/proxies/spread")
async def spread_proxies_api(payload: ProxySpreadRequest | None = None):
    vid = payload.vault_id if payload else None
    return fleet.spread_accounts_evenly(vault_id=vid)


@app.post("/api/proxies/{proxy_id}/rotate")
async def rotate_proxy_api(proxy_id: int, request: Request):
    p = db.get_proxy(proxy_id)
    if not p:
        raise HTTPException(status_code=404, detail="Proxy tidak ditemukan")
    if p.get("external_id"):
        _require_owner(request)
        cfg = db.get_provider_config("urnetwork")
        if not cfg or not cfg.get("encrypted_secret"):
            raise HTTPException(status_code=400, detail="URnetwork API Key belum terhubung.")
        token = vault.decrypt(cfg["encrypted_secret"])
        try:
            await urnetwork.rotate_ur_proxy_exit(token, p["external_id"])
            res = await fleet.test_proxies(proxy_ids=[proxy_id])
            fleet.push_event("success", f"URnetwork exit IP untuk Proxy #{proxy_id} berhasil di-rotate.")
            return {"ok": True, "rotated": True, "test": res}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    res = await fleet.test_proxies(proxy_ids=[proxy_id])
    return {"ok": True, "rotated": False, "test": res}


@app.patch("/api/proxies/{proxy_id}")
async def patch_proxy(proxy_id: int, payload: ProxyToggle, request: Request):
    p = db.get_proxy(proxy_id)
    if not p:
        raise HTTPException(status_code=404, detail="Proxy tidak ditemukan")
    if p.get("pool_type") == "smart":
        _require_owner(request)
    db.toggle_proxy(proxy_id, payload.enabled)
    return {"ok": True}


@app.delete("/api/proxies/{proxy_id}")
async def remove_proxy(proxy_id: int, request: Request):
    p = db.get_proxy(proxy_id)
    if not p:
        raise HTTPException(status_code=404, detail="Proxy tidak ditemukan")
    if p.get("pool_type") == "smart":
        _require_owner(request)
    db.delete_proxy(proxy_id)
    return {"ok": True}


@app.delete("/api/proxies")
async def remove_all_proxies(request: Request, pool_type: str | None = None):
    if pool_type != "custom":
        _require_owner(request)
    removed = db.clear_proxies(pool_type=pool_type)
    fleet.push_event("info", f"Menghapus {removed} proxy dari pool.")
    return {"removed": removed}


# ---------- URnetwork (ur.io) SmartProxy Provider Endpoints (Owner Only) ----------

async def _sync_urnetwork_token(token: str) -> int:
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
            encrypted_url=vault.encrypt(chosen),
            group_name="URnetwork",
            pool_type="smart",
            protocol=proto,
            country=item.get("country") or "",
            external_id=item.get("external_id") or "",
        )
        synced += 1
    return synced


@app.post("/api/urnetwork/connect")
async def connect_urnetwork_api(payload: UrConnectPayload, request: Request):
    _require_owner(request)
    raw_in = (payload.api_key or payload.auth_code or "").strip()
    if not raw_in:
        raise HTTPException(status_code=400, detail="Masukkan URnetwork API Key (urn_...) atau Auth Code dari ur.io.")

    token = ""
    # Auto-detect credential type:
    # 1. Long-lived API key starts with "urn_"
    # 2. Raw JWT starts with "eyJ" (3 dot-separated parts)
    # 3. Everything else (including long URnetwork Auth Codes!) -> exchange via POST /auth/code-login
    is_api_key = raw_in.startswith("urn_")
    is_jwt = raw_in.startswith("eyJ") and raw_in.count(".") == 2

    if is_api_key:
        token = raw_in
    elif is_jwt:
        # Try as Bearer JWT first; if rejected, try exchanging as auth_code
        try:
            synced = await _sync_urnetwork_token(raw_in)
            token = raw_in
        except Exception:
            token = ""
    if not token:
        try:
            token = await urnetwork.exchange_auth_code_for_api_key(raw_in)
        except Exception as exc:
            # Final fallback: try raw_in directly as Bearer token in case it's a custom API key format
            try:
                await _sync_urnetwork_token(raw_in)
                token = raw_in
            except Exception:
                msg = f"Gagal auth URnetwork: {exc}"
                fleet.push_event("error", msg)
                raise HTTPException(status_code=400, detail=msg)

    try:
        synced = await _sync_urnetwork_token(token)
    except Exception as exc:
        msg = f"Gagal sync proxy URnetwork: {exc}"
        fleet.push_event("error", msg)
        raise HTTPException(status_code=400, detail=msg)

    db.save_provider_config(
        "urnetwork",
        vault.encrypt(token),
        {"synced_count": synced, "key_prefix": token[:10] + "…"},
    )
    fleet.push_event("success", f"[Owner] URnetwork (ur.io) terhubung! {synced} proxy disinkronkan ke Smart Proxy Pool.")
    return {"ok": True, "synced": synced}


@app.delete("/api/urnetwork/disconnect")
async def disconnect_urnetwork_api(request: Request):
    _require_owner(request)
    db.delete_provider_config("urnetwork")
    fleet.push_event("info", "[Owner] Koneksi API URnetwork diputuskan.")
    return {"ok": True}


@app.post("/api/urnetwork/sync")
async def sync_urnetwork_api(request: Request):
    _require_owner(request)
    cfg = db.get_provider_config("urnetwork")
    if not cfg or not cfg.get("encrypted_secret"):
        raise HTTPException(status_code=400, detail="URnetwork belum terhubung.")
    token = vault.decrypt(cfg["encrypted_secret"])
    try:
        synced = await _sync_urnetwork_token(token)
        db.save_provider_config(
            "urnetwork",
            cfg["encrypted_secret"],
            {**(cfg.get("meta") or {}), "synced_count": synced},
        )
        fleet.push_event("success", f"[Owner] Sync URnetwork selesai: {synced} proxy aktif di Smart Proxy Pool.")
        return {"ok": True, "synced": synced}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/urnetwork/provision")
async def provision_urnetwork_api(payload: UrProvisionPayload, request: Request):
    _require_owner(request)
    cfg = db.get_provider_config("urnetwork")
    if not cfg or not cfg.get("encrypted_secret"):
        raise HTTPException(status_code=400, detail="Hubungkan URnetwork API Key dulu.")
    token = vault.decrypt(cfg["encrypted_secret"])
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
                    encrypted_url=vault.encrypt(res["url"]),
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
        await fleet.test_proxies(proxy_ids=created_ids)
    fleet.push_event(
        "success" if created_ids else "error",
        f"[Owner] Provision URnetwork: {len(created_ids)} proxy baru dibuat" + (f" ({len(errors)} gagal)" if errors else "."),
    )
    return {"created": len(created_ids), "proxy_ids": created_ids, "errors": errors[:5]}


# ---------- Premium Proxy (Residential Sticky Gateway) Endpoints ----------

@app.post("/api/premium-proxy/config")
async def save_premium_gateway_api(payload: PremiumGatewayPayload, request: Request):
    _require_owner(request)
    existing = db.get_provider_config("premium_gateway")
    prev_meta = (existing or {}).get("meta") or {}
    tpl = payload.template_url.strip()

    if tpl:
        # Validate template parses cleanly after expanding sample placeholders
        sample = expand_gateway_template(tpl, 1, "t1", payload.default_country or "SG", payload.session_ttl_min)
        try:
            display_host, _ = mask_proxy_display(sample)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Format Gateway Template tidak valid: {exc}")
        enc_secret = vault.encrypt(tpl)
    elif existing and existing.get("encrypted_secret"):
        enc_secret = existing["encrypted_secret"]
        display_host = prev_meta.get("display_host", "")
    else:
        raise HTTPException(status_code=400, detail="Masukkan URL Gateway Template dulu (misal http://user-session-{session}:pass@gate.provider.com:7000).")

    mode = "pause" if payload.depletion_mode == "pause" else "fallback_standard"
    meta = {
        **prev_meta,
        "provider_name": payload.provider_name.strip() or "Residential Gateway",
        "display_host": display_host,
        "default_country": (payload.default_country or "SG").strip().upper(),
        "session_ttl_min": payload.session_ttl_min,
        "quota_gb": payload.quota_gb,
        "cost_per_gb": payload.cost_per_gb,
        "depletion_mode": mode,
        "bytes_used": int(prev_meta.get("bytes_used") or 0),
    }
    db.save_provider_config("premium_gateway", enc_secret, meta)
    fleet.push_event("success", f"[Owner] Premium Proxy Gateway '{meta['provider_name']}' disimpan (AES-256-GCM).")
    return {"ok": True, "display_host": display_host}


@app.post("/api/premium-proxy/test")
async def test_premium_gateway_api(request: Request):
    _require_owner(request)
    cfg = db.get_provider_config("premium_gateway")
    if not cfg or not cfg.get("encrypted_secret"):
        raise HTTPException(status_code=400, detail="Premium Proxy Gateway belum dikonfigurasi.")
    meta = cfg.get("meta") or {}
    tpl = vault.decrypt(cfg["encrypted_secret"])
    cc = meta.get("default_country") or "SG"
    ttl = int(meta.get("session_ttl_min") or 60)
    sample = expand_gateway_template(tpl, 999, secrets.token_hex(2), cc, ttl)
    res = await test_proxy_health(sample, timeout=12.0)
    if res["ok"]:
        meta["last_ping_ms"] = res["ping_ms"]
        meta["last_exit_ip"] = res["exit_ip"]
        meta["last_country"] = res["country"] or cc
        db.save_provider_config("premium_gateway", cfg["encrypted_secret"], meta)
        fleet.push_event("success", f"Premium Gateway OK! {meta['last_country']} · {round(res['ping_ms'])} ms ({res['exit_ip']})")
    else:
        fleet.push_event("error", f"Premium Gateway test gagal: {res['error']}")
    return res


@app.post("/api/premium-proxy/topup")
async def topup_premium_gateway_api(payload: PremiumTopupPayload, request: Request):
    _require_owner(request)
    cfg = db.get_provider_config("premium_gateway")
    if not cfg:
        raise HTTPException(status_code=400, detail="Simpan konfigurasi Premium Proxy Gateway dulu.")
    meta = cfg.get("meta") or {}
    if payload.reset_used:
        meta["bytes_used"] = 0
    meta["quota_gb"] = round(float(meta.get("quota_gb") or 0.0) + float(payload.add_gb), 2)
    db.save_provider_config("premium_gateway", cfg["encrypted_secret"], meta)
    fleet.push_event("success", f"[Owner] Quota Premium Proxy ditambah +{payload.add_gb} GB (total {meta['quota_gb']} GB).")
    return {"ok": True, "quota_gb": meta["quota_gb"]}


@app.post("/api/premium-proxy/fallback")
async def set_premium_fallback_api(payload: PremiumFallbackPayload):
    cfg = db.get_provider_config("premium_gateway")
    mode = "pause" if payload.depletion_mode == "pause" else "fallback_standard"
    if cfg:
        meta = {**(cfg.get("meta") or {}), "depletion_mode": mode}
        db.save_provider_config("premium_gateway", cfg["encrypted_secret"], meta)
    return {"ok": True, "depletion_mode": mode}


@app.delete("/api/premium-proxy/config")
async def delete_premium_gateway_api(request: Request):
    _require_owner(request)
    db.delete_provider_config("premium_gateway")
    fleet.push_event("info", "[Owner] Konfigurasi Premium Proxy Gateway dihapus.")
    return {"ok": True}


@app.get("/api/game-settings")
async def get_game_settings_api():
    return db.get_game_settings()


@app.put("/api/game-settings")
async def update_game_settings_api(payload: dict[str, Any]):
    saved = db.save_game_settings(payload)
    fleet.push_event("success", "Game Settings disimpan (otomatis masuk ke NAATH_SETTINGS saat Start/Restart).")
    return saved


@app.post("/api/fleet/start")
async def start_fleet(payload: FleetStartRequest):
    accounts = db.list_accounts()
    if payload.account_ids:
        target_ids = payload.account_ids
    elif payload.vault_id is not None:
        target_ids = [
            a["id"]
            for a in accounts
            if not a["is_spare"] and a.get("vault_id") == payload.vault_id
        ]
    else:
        target_ids = [
            a["id"]
            for a in accounts
            if not a["is_spare"]
            and (not payload.group_name or payload.group_name == "ALL" or a["group_name"] == payload.group_name)
        ]
    if not target_ids:
        raise HTTPException(status_code=400, detail="Tidak ada akun aktif (non-spare) untuk dijalankan.")
    try:
        if not payload.dry_run and payload.target == "naath-engine":
            return await fleet.launch_naath_engine_fleet(target_ids, payload.profile_id)
        use_remote = (
            not payload.dry_run
            and (
                payload.target == "remote"
                or (payload.target == "auto" and fleet.has_online_remote_node())
            )
        )
        if use_remote:
            return fleet.enqueue_remote_launch(target_ids, payload.profile_id)
        if not payload.dry_run and payload.target == "auto" and detect_naath_engine_binary() is not None:
            return await fleet.launch_naath_engine_fleet(target_ids, payload.profile_id)
        return await fleet.launch_accounts(target_ids, payload.profile_id, dry_run=payload.dry_run)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/fleet/stop")
async def stop_fleet():
    if fleet.has_online_remote_node() or fleet._remote_account_ids:
        fleet.enqueue_remote_stop(None)
    stopped = await fleet.stop_all()
    return {"stopped": stopped}


@app.post("/api/fleet/demo")
async def spawn_demo_fleet(payload: DemoSpawnRequest):
    """Create & optionally start simulated tabs to preview Dot-Matrix & TrackStats safely."""
    profiles = db.list_profiles()
    if not profiles:
        raise HTTPException(status_code=400, detail="Tidak ada profile.")
    profile_id = profiles[0]["id"]

    # Clean old demo accounts first
    for acc in db.list_accounts():
        if acc["is_demo"]:
            await fleet.stop_account(acc["id"], silent=True)
    db.delete_demo_accounts()

    new_ids: list[int] = []
    spare_count = max(2, payload.count // 12)
    prefixes = ["rove_tab", "farm_bot", "afk_node"]
    prefix = random.choice(prefixes)

    for i in range(1, payload.count + 1):
        is_spare = i > (payload.count - spare_count)
        fake_cookie = f"DEMO-COOKIE-{i:04d}-{random.randint(10000,99999)}"
        aid = db.add_account(
            label=f"{prefix}_{i:03d}" + ("_spare" if is_spare else ""),
            group_name=payload.group_name,
            encrypted_cookie=vault.encrypt(fake_cookie),
            cookie_fp=vault.fingerprint(fake_cookie),
            is_spare=is_spare,
            is_demo=True,
        )
        if not is_spare:
            new_ids.append(aid)

    fleet.push_event(
        "info",
        f"Demo Fleet dibuat: {len(new_ids)} tab aktif + {spare_count} akun cadangan (simulasi aman tanpa cookie asli).",
    )
    if payload.auto_start:
        await fleet.launch_accounts(new_ids, profile_id, dry_run=True)
    return {"created": payload.count, "started": len(new_ids), "spares": spare_count}


@app.delete("/api/fleet/demo")
async def clear_demo_fleet():
    for acc in db.list_accounts():
        if acc["is_demo"]:
            await fleet.stop_account(acc["id"], silent=True)
    removed = db.delete_demo_accounts()
    fleet.push_event("info", f"Menghapus {removed} akun demo.")
    return {"removed": removed}


@app.get("/api/remote/info")
async def get_remote_bridge_info(request: Request):
    """Return Owner-only ingest token & VPS cluster setup details."""
    _require_owner(request)
    return {
        "ingest_token": fleet.ingest_token,
        "push_path": "/api/remote/push",
        "poll_path": "/api/remote/poll",
        "rove_release": ROVE_RELEASE_TAG,
        "rove_linux_url": ROVE_LINUX_URL,
        "online_nodes": fleet.get_online_remote_nodes(),
    }


@app.post("/api/remote/rotate-token")
async def rotate_remote_ingest_token(request: Request):
    """Owner-only rotation of X-Ingest-Token (immediately invalidates compromised/old VPS workers)."""
    _require_owner(request)
    global INGEST_TOKEN
    new_tok = "nf_" + secrets.token_urlsafe(24)
    tok_path = DATA_DIR / ".ingest.token"
    tok_path.write_text(new_tok + "\n", encoding="utf-8")
    lock_file_permissions(tok_path)
    INGEST_TOKEN = new_tok
    fleet.ingest_token = new_tok
    fleet.push_event("warn", "[Owner] Node Ingest Token di-rotate! Update NODE_TOKEN di VPS Worker kamu.")
    return {"ok": True, "ingest_token": new_tok}


def _apply_remote_tabs(payload: RemotePushPayload) -> list[int]:
    valid_statuses = {"idle", "waiting", "joining", "running", "issue", "stopped"}
    updated_ids: list[int] = []
    for tab in payload.tabs:
        status = tab.status if tab.status in valid_statuses else "running"
        activity = tab.activity
        last_error = (tab.last_error or "").strip()

        # Auto-extract clear error from incoming Rove JSON logs if last_error wasn't parsed on remote node
        if not last_error and tab.logs:
            for ln in reversed(tab.logs):
                s = str(ln).strip()
                if s.startswith("{") and s.endswith("}"):
                    _, parsed_err, _ = fleet._inspect_rove_json_summary(tab.account_id or 0, s)
                    if parsed_err:
                        last_error = parsed_err
                        break

        # If a remote Rove process stays alive >= 8s with >15 MB RSS, it is connected and running live!
        if (
            status == "joining"
            and (tab.uptime_sec or 0) >= 8
            and (tab.ram_mb or 0.0) >= 15.0
        ):
            status = "running"
            if not activity or activity.startswith("Connecting"):
                activity = "Connected (Colab Live)"

        aid = None
        if tab.account_id is not None and db.get_account_with_secret(tab.account_id):
            aid = tab.account_id
            db.set_account_status(aid, status, last_error[:200])
        else:
            aid = db.upsert_remote_account(
                label=tab.label.strip(),
                group_name=tab.group_name.strip() or payload.node_name,
                status=status,
                last_error=last_error[:200],
            )
        parsed_extra: dict[str, Any] | None = tab.extra
        if parsed_extra is None and tab.logs:
            for ln in reversed(tab.logs):
                s = str(ln)
                if "[TRACKSTATS]" in s:
                    raw_j = s.split("[TRACKSTATS]", 1)[1].strip()
                    try:
                        jobj = json.loads(raw_j)
                        if isinstance(jobj, dict):
                            ex = jobj.get("extra")
                            if isinstance(ex, dict):
                                parsed_extra = ex
                            else:
                                rest = {
                                    k: v
                                    for k, v in jobj.items()
                                    if k not in ("primary", "secondary", "activity")
                                }
                                if rest:
                                    parsed_extra = rest
                            break
                    except Exception:
                        pass

        db.update_telemetry(
            aid,
            primary_metric=tab.primary[:80] if tab.primary is not None else None,
            secondary_metric=tab.secondary[:80] if tab.secondary is not None else None,
            activity=activity[:80] if activity is not None else None,
            extra=parsed_extra,
            ram_mb=round(max(0.0, tab.ram_mb), 2) if tab.ram_mb is not None else None,
            cpu_pct=round(max(0.0, tab.cpu_pct), 1) if tab.cpu_pct is not None else None,
            uptime_sec=max(0, tab.uptime_sec) if tab.uptime_sec is not None else None,
        )
        if tab.logs:
            fleet.append_remote_logs(aid, tab.logs)
        updated_ids.append(aid)

    if payload.event_message:
        fleet.push_event(
            payload.event_level if payload.event_level in ("info", "success", "warn", "error") else "info",
            f"[{payload.node_name}] {payload.event_message[:200]}",
        )
    return updated_ids


@app.post("/api/remote/push")
async def push_remote_trackstats(
    payload: RemotePushPayload,
    x_ingest_token: str | None = Header(default=None),
):
    """Receive live TrackStats, status, RAM, and stdout logs from a remote Colab/VPS worker."""
    if not x_ingest_token or not secrets.compare_digest(x_ingest_token.strip(), fleet.ingest_token):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Ingest-Token")
    updated_ids = _apply_remote_tabs(payload)
    return {"ok": True, "updated": len(updated_ids)}


@app.post("/api/remote/poll")
async def poll_remote_node(
    payload: RemotePushPayload,
    x_ingest_token: str | None = Header(default=None),
):
    """Bidirectional VPS/Colab Node heartbeat: receives live TrackStats + returns queued Start/Stop jobs."""
    if not x_ingest_token or not secrets.compare_digest(x_ingest_token.strip(), fleet.ingest_token):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Ingest-Token")
    updated_ids = _apply_remote_tabs(payload)
    commands = fleet.register_remote_heartbeat(
        node_name=payload.node_name,
        cpus=payload.cpus,
        ram_used_gb=payload.ram_used_gb,
        ram_total_gb=payload.ram_total_gb,
        active_tabs=payload.active_tabs,
    )
    return {"ok": True, "updated": len(updated_ids), "commands": commands}


@app.post("/api/system/bench-naath")
async def bench_naath_engine(payload: BenchNaathRequest):
    """Run the Pure-Rust single-process multi-session scale benchmark directly from the dashboard."""
    try:
        return await fleet.run_naath_benchmark(sessions=payload.sessions, seconds=payload.seconds)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal menjalankan benchmark: {exc}")


@app.post("/api/system/download-rove")
async def download_rove_binary():
    """Download the official Rove CLI release binary for the current OS."""
    target_dir = DATA_DIR / "bin"
    target_dir.mkdir(parents=True, exist_ok=True)

    def _download() -> str:
        req_headers = {"User-Agent": "NaathFarm/1.0"}
        if IS_WINDOWS:
            req = urllib.request.Request(ROVE_WINDOWS_ZIP_URL, headers=req_headers)
            with urllib.request.urlopen(req, timeout=120) as resp:
                raw_zip = resp.read()
            with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
                for member in zf.namelist():
                    if member.lower().endswith("rove.exe"):
                        dest = target_dir / "rove.exe"
                        dest.write_bytes(zf.read(member))
                        return str(dest)
            raise RuntimeError("rove.exe tidak ditemukan di dalam arsip rilis.")
        else:
            dest = target_dir / "rove"
            req = urllib.request.Request(ROVE_LINUX_URL, headers=req_headers)
            with urllib.request.urlopen(req, timeout=120) as resp:
                dest.write_bytes(resp.read())
            os.chmod(dest, 0o755)
            return str(dest)

    try:
        saved_path = await asyncio.to_thread(_download)
        fleet.push_event("success", f"Binary Rove ({ROVE_RELEASE_TAG}) siap di {saved_path}")
        return {"ok": True, "path": saved_path, "release": ROVE_RELEASE_TAG}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal download Rove: {exc}")


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    try:
        while True:
            await ws.send_json(build_state_snapshot())
            await asyncio.sleep(1.0)
    except (WebSocketDisconnect, Exception):
        pass


if __name__ == "__main__":
    import uvicorn

    host = os.environ.get("ROVE_PANEL_HOST", "127.0.0.1")
    port = int(os.environ.get("ROVE_PANEL_PORT", "8080"))
    uvicorn.run("app:app", host=host, port=port, reload=False)
