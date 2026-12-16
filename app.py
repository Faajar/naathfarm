"""NaathFarm — Single-Node Headless Roblox Fleet Dashboard (FastAPI + WebSocket)."""

import asyncio
import base64
from contextlib import asynccontextmanager
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import random
import re
from typing import Any
import urllib.request
import zipfile

from fastapi import FastAPI, Header, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, PlainTextResponse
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
from trade_hub import (
    DEFAULT_TRADE_FILTERS,
    TradeHubManager,
    find_quiet_public_server,
    find_quiet_public_servers,
    resolve_roblox_bankers,
)
from vault import CookieVault
from worker import FleetManager, classify_issue_reason, resolve_roblox_username_from_cookie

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


def _load_or_create_session_secret() -> str:
    env_sec = os.environ.get("NAATH_SESSION_SECRET", "").strip()
    if env_sec:
        return env_sec
    sec_path = DATA_DIR / ".session.secret"
    if sec_path.is_file():
        s = sec_path.read_text(encoding="utf-8").strip()
        if len(s) >= 24:
            return s
    s = secrets.token_urlsafe(36)
    sec_path.write_text(s + "\n", encoding="utf-8")
    lock_file_permissions(sec_path)
    return s


INGEST_TOKEN = _load_or_create_ingest_token()
OWNER_KEY = _load_or_create_owner_key()
SESSION_SECRET = _load_or_create_session_secret()
SESSION_COOKIE_NAME = "nf_session"
OWNER_COOKIE_NAME = "nf_owner_session"
OWNER_SESSION_TOKEN = hmac.new(
    OWNER_KEY.encode("utf-8"), b"naathfarm-owner-v1", hashlib.sha256
).hexdigest()
LOCAL_PORT = int(os.environ.get("ROVE_PANEL_PORT", "8080"))
fleet = FleetManager(vault, ingest_token=INGEST_TOKEN, local_port=LOCAL_PORT)
trade_hub = TradeHubManager(fleet)
fleet.on_trade_line = trade_hub.handle_script_line

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
GMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]{1,64}@(?:gmail|googlemail)\.com$", re.IGNORECASE)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return f"pbkdf2_sha256$200000${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        alg, iters_s, salt_hex, dk_hex = stored.split("$", 3)
        if alg != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iters_s))
        return hmac.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


def create_session_token(user_id: int, role: str) -> str:
    payload = json.dumps({"uid": int(user_id), "role": role, "iat": int(time.time())}, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    sig = hmac.new(SESSION_SECRET.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def parse_session_token(token: str) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    try:
        b64, sig = token.split(".", 1)
        expected = hmac.new(SESSION_SECRET.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        pad = "=" * (-len(b64) % 4)
        data = json.loads(base64.urlsafe_b64decode(b64 + pad).decode("utf-8"))
        uid = int(data.get("uid") or 0)
        if uid <= 0:
            return None
        return db.get_user_by_id(uid)
    except Exception:
        return None


def _public_user(u: dict[str, Any] | None) -> dict[str, Any] | None:
    if not u:
        return None
    return {
        "id": u["id"],
        "username": u["username"],
        "email": u.get("email") or "",
        "role": u["role"],
        "is_owner": u["is_owner"],
        "max_tabs": u["max_tabs"],
        "expires_at": u["expires_at"],
        "is_expired": u["is_expired"],
        "is_banned": u["is_banned"],
    }


def _set_session_cookie(response: Response, user: dict[str, Any]) -> None:
    tok = create_session_token(user["id"], user["role"])
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=tok,
        httponly=True,
        samesite="lax",
        max_age=86400 * 30,
        path="/",
    )


def _get_current_user_optional(request: Request) -> dict[str, Any] | None:
    tok = request.cookies.get(SESSION_COOKIE_NAME, "")
    u = parse_session_token(tok)
    if u and not u.get("is_banned"):
        return u
    # Optional CLI/API automation fallback via X-Owner-Key header (never shown in UI)
    hdr = request.headers.get("X-Owner-Key", "").strip()
    if hdr and hmac.compare_digest(hdr, OWNER_KEY):
        owners = [x for x in db.list_users_admin() if x["is_owner"]]
        if owners:
            return db.get_user_by_id(owners[0]["id"])
        return {"id": 0, "username": "Owner", "role": "owner", "is_owner": True, "max_tabs": 99999, "expires_at": None, "is_expired": False, "is_banned": False}
    return None


def _require_user(request: Request) -> dict[str, Any]:
    u = _get_current_user_optional(request)
    if not u:
        raise HTTPException(status_code=401, detail="Silakan login terlebih dahulu.")
    if u.get("is_banned"):
        raise HTTPException(status_code=403, detail="Akun kamu sedang dinonaktifkan oleh Owner.")
    return u


def _is_owner_request(request: Request) -> bool:
    u = _get_current_user_optional(request)
    if u and u.get("is_owner"):
        return True
    cookie_val = request.cookies.get(OWNER_COOKIE_NAME, "")
    if cookie_val and hmac.compare_digest(cookie_val, OWNER_SESSION_TOKEN):
        return True
    return False


def _require_owner(request: Request) -> dict[str, Any]:
    u = _get_current_user_optional(request)
    if u and u.get("is_owner"):
        return u
    if _is_owner_request(request):
        return {"id": 0, "username": "Owner", "role": "owner", "is_owner": True, "max_tabs": 99999, "expires_at": None, "is_expired": False, "is_banned": False}
    raise HTTPException(
        status_code=403,
        detail="Akses ditolak: khusus Owner NaathFarm.",
    )


def _check_account_access(user: dict[str, Any], acc: dict[str, Any] | None) -> dict[str, Any]:
    if not acc:
        raise HTTPException(status_code=404, detail="Akun tidak ditemukan")
    if not user.get("is_owner") and acc.get("user_id") != user["id"]:
        raise HTTPException(status_code=403, detail="Akses akun ditolak.")
    return acc


def _check_vault_access(user: dict[str, Any], v: dict[str, Any] | None) -> dict[str, Any]:
    if not v:
        raise HTTPException(status_code=404, detail="Vault tidak ditemukan")
    if not user.get("is_owner") and v.get("user_id") != user["id"]:
        raise HTTPException(status_code=403, detail="Akses Vault ditolak.")
    return v


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await fleet.start_background_tasks()
    try:
        yield
    finally:
        await trade_hub.shutdown()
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
    password: str = Field(default="", max_length=256)
    is_spare: bool = False


class AccountBulkImport(BaseModel):
    raw_lines: str
    group_name: str = Field(default="Default", max_length=40)
    vault_id: int | None = None
    is_spare: bool = False


class AccountCookieExport(BaseModel):
    account_ids: list[int] = Field(min_length=1, max_length=500)
    format: str = Field(default="cookie", max_length=24)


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


class AuthLoginPayload(BaseModel):
    username: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=6, max_length=128)


class AuthRegisterPayload(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    email: str = Field(min_length=6, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    license_key: str = Field(default="", max_length=64)


class RedeemKeyPayload(BaseModel):
    code: str = Field(min_length=4, max_length=64)


class AdminUserUpdatePayload(BaseModel):
    max_tabs: int | None = Field(default=None, ge=0, le=100000)
    extend_days: int | None = Field(default=None, ge=0, le=3650)
    clear_expiry: bool = False
    is_banned: bool | None = None


class AdminKeyCreatePayload(BaseModel):
    tabs: int = Field(default=100, ge=1, le=50000)
    duration_days: int = Field(default=7, ge=1, le=365)
    count: int = Field(default=1, ge=1, le=20)
    note: str = Field(default="", max_length=120)


class VaultPayload(BaseModel):
    name: str = Field(min_length=1, max_length=48)
    game_id: int | None = None
    color: str = Field(default="#10b981", max_length=16)
    proxy_group: str = Field(default="Default", max_length=40)


class FolderScriptPayload(BaseModel):
    vault_id: int | None = None
    profile_id: int | None = None
    script_id: int | None = None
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


class TradeSweepStartPayload(BaseModel):
    receiver_account_id: int | None = None
    receiver_account_ids: list[int] | None = Field(default=None, max_length=50)
    external_bankers: list[str] | None = Field(default=None, max_length=50)
    vault_id: int | None = None
    sender_account_ids: list[int] | None = None
    place_id: int = Field(default=127888232241302, ge=1)
    farm_profile_id: int | None = None
    filters: dict[str, bool] = Field(default_factory=lambda: dict(DEFAULT_TRADE_FILTERS))
    batch_size: int = Field(default=3, ge=1, le=10)
    manual_job_id: str = Field(default="", max_length=4096)
    resume_farming: bool = True
    receiver_script_id: int | None = None
    sender_script_id: int | None = None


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
    # Gross positive gem gains across rolling window (so Auto-Summon spending never zeroes Gems/h!)
    gross_dg = 0
    prev_g = base[1]
    for pt in hist:
        if pt[0] > base[0]:
            if pt[1] > prev_g:
                gross_dg += pt[1] - prev_g
            prev_g = pt[1]
    if cur_gems > prev_g:
        gross_dg += cur_gems - prev_g
    dg = max(gross_dg, cur_gems - base[1], 0)
    ds = max(0, cur_story - base[2])
    dw = max(0, cur_wave - base[3])
    dm = max(0, cur_mythic - base[4])
    gph = dg / elapsed_h if (now - base[0]) >= 15.0 else 0.0
    return dg, ds, dw, dm, gph


def build_state_snapshot(user: dict[str, Any] | None = None) -> dict[str, Any]:
    uid = user["id"] if (user and int(user.get("id") or 0) > 0) else None
    is_owner = bool(user and user.get("is_owner"))
    accounts = db.list_accounts(user_id=uid)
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
        acc_gph = int(ex.get("gems_per_hour") or 0)
        if acc_gph <= 0 and g1[4] > 0:
            acc_gph = round(g1[4])
            ex["gems_per_hour"] = acc_gph
        if acc_gph > 0:
            gph_sum += acc_gph
            gph_cnt += 1
            best_gph = max(best_gph, acc_gph)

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

    proxies_list = db.list_proxies(include_secret=False, user_id=uid)
    ur_cfg = db.get_provider_config("urnetwork")
    smart_gw_cfg = db.get_provider_config("smart_gateway")
    smart_gw_configured = smart_gw_cfg is not None and bool(smart_gw_cfg.get("encrypted_secret"))
    smart_gw_meta = (smart_gw_cfg or {}).get("meta") or {}
    smart_gw_bytes = int(smart_gw_meta.get("bytes_used") or 0)
    smart_gw_used_gb = round(smart_gw_bytes / 1_000_000_000.0, 4)
    smart_gw_quota_gb = float(smart_gw_meta.get("quota_gb") or 0.0)
    smart_gw_left_gb = round(max(0.0, smart_gw_quota_gb - smart_gw_used_gb), 3) if smart_gw_quota_gb > 0 else 0.0

    smart_proxies = [p for p in proxies_list if p.get("pool_type") == "smart"]
    custom_proxies = [p for p in proxies_list if p.get("pool_type") != "smart"]
    visible_proxies = proxies_list if is_owner else custom_proxies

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

    prem_cfg = db.get_provider_config("premium_gateway")
    prem_meta = (prem_cfg or {}).get("meta") or {}
    prem_bytes = int(prem_meta.get("bytes_used") or 0)
    prem_used_gb = round(prem_bytes / 1_000_000_000.0, 4)
    prem_quota_gb = float(prem_meta.get("quota_gb") or 0.0)
    prem_left_gb = round(max(0.0, prem_quota_gb - prem_used_gb), 3) if prem_quota_gb > 0 else 0.0
    prem_accounts = sum(1 for a in accounts if a.get("vault_proxy_mode") == "premium")
    prem_running = sum(1 for a in accounts if a.get("vault_proxy_mode") == "premium" and a["status"] == "running")

    smart_protected = sum(
        1
        for a in accounts
        if a.get("assigned_proxy_id")
        or a.get("vault_proxy_mode") == "premium"
        or (smart_gw_configured and (a.get("vault_proxy_mode") or "smart") in ("smart", "countries"))
    )

    smartproxy_summary = {
        "bridge_port": fleet.proxy_bridge.port if is_owner else 0,
        "smart_count": len(smart_proxies),
        "smart_enabled": sum(1 for p in smart_proxies if p["enabled"]),
        "custom_count": len(custom_proxies),
        "healthy_count": (
            sum(1 for p in proxies_list if p["enabled"] and p.get("health") in ("healthy", "untested"))
            + (1 if smart_gw_configured else 0)
        ),
        "accounts_assigned": smart_protected,
        "total_bytes": (sum(int(p.get("bytes_used") or 0) for p in proxies_list) + prem_bytes + smart_gw_bytes) if is_owner else 0,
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

    vaults_list = db.list_vaults(user_id=uid)
    games_list = db.list_games()
    acc_by_game: dict[int, int] = {}
    for a in accounts:
        gid = int(a.get("game_id") or 0)
        acc_by_game[gid] = acc_by_game.get(gid, 0) + 1
    for g in games_list:
        g["account_count"] = acc_by_game.get(int(g["id"]), 0)

    own_aids = {a["id"] for a in accounts}
    visible_events = (
        list(fleet.events)
        if is_owner
        else [ev for ev in fleet.events if ev.get("account_id") in own_aids]
    )

    visible_accounts = []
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

    return {
        "user": _public_user(user),
        "host": fleet.host_metrics() if is_owner else None,
        "remote_nodes": fleet.get_online_remote_nodes() if is_owner else [],
        "summary": summary_payload,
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
        "accounts": visible_accounts,
        "games": games_list,
        "vaults": (
            vaults_list
            if is_owner
            else [{k: v for k, v in vrow.items() if k != "script_id"} for vrow in vaults_list]
        ),
        "scripts": db.list_scripts() if is_owner else [],
        "profiles": (
            db.list_profiles()
            if is_owner
            else [
                {
                    "id": p["id"],
                    "name": p["name"],
                    "place_id": p["place_id"],
                }
                for p in db.list_profiles()
            ]
        ),
        "proxies": visible_proxies,
        "smartproxy": smartproxy_summary,
        "game_settings": db.get_game_settings(user_id=uid),
        "vault_game_settings": db.list_vault_game_settings(user_id=uid),
        "game_settings_defaults": db.DEFAULT_GAME_SETTINGS,
        "trade": trade_hub.get_status(user["id"]) if user else None,
        "events": visible_events,
    }


# ---------- Routes ----------

@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/state")
async def get_state(request: Request):
    user = _require_user(request)
    return build_state_snapshot(user)


@app.post("/api/accounts")
async def create_account(payload: AccountCreate, request: Request):
    user = _require_user(request)
    if payload.vault_id is not None:
        _check_vault_access(user, db.get_vault(payload.vault_id))
    label = payload.label.strip()
    resolved_uid = None
    if not label or re.match(r"^acc_\d+$", label, re.IGNORECASE):
        uname, r_uid = await asyncio.to_thread(resolve_roblox_username_from_cookie, payload.cookie)
        if uname:
            label = uname
            resolved_uid = r_uid
    enc = vault.encrypt(payload.cookie)
    enc_pw = vault.encrypt(payload.password.strip()) if payload.password.strip() else ""
    fp = vault.fingerprint(payload.cookie)
    aid = db.add_account(
        label=label or f"user_{fp[:6]}",
        group_name=payload.group_name.strip() or "Default",
        encrypted_cookie=enc,
        encrypted_password=enc_pw,
        cookie_fp=fp,
        is_spare=payload.is_spare,
        vault_id=payload.vault_id,
        user_id=user["id"] if user["id"] > 0 else None,
    )
    if resolved_uid:
        db.update_telemetry(aid, primary_metric=f"@{label} (UID {resolved_uid})", activity="Cookie Valid")
    fleet.push_event("info", f"Account '{label}' added.", aid)
    return {"id": aid, "label": label, "cookie_fp": fp}


def parse_account_line(raw_line: str) -> tuple[str | None, str | None, str] | None:
    """Parse flexible formats: `cookie`, `usn:cookie`, `usn:pw:cookie`, or `usn|pw|cookie`.
    Returns `(explicit_label_or_None, password_or_None, cookie)` so cookie-only lines resolve the real Roblox username."""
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
            return None, None, cookie
        sep = ":" if ":" in prefix else ("|" if "|" in prefix else (";" if ";" in prefix else None))
        if sep:
            parts = prefix.split(sep, 1)
            label = parts[0].strip()
            pw = parts[1].strip() if len(parts) > 1 else ""
            return (label[:64] if label else None), (pw[:256] if pw else None), cookie
        label = prefix.strip()
        return (label[:64] if label else None), None, cookie

    # 2. Cookie without `_|WARNING:` marker: support `cookie`, `usn:cookie`, `usn:pw:cookie`
    sep = ":" if ":" in line else ("|" if "|" in line else (";" if ";" in line else None))
    if sep:
        parts = [p.strip() for p in line.split(sep) if p.strip()]
        if len(parts) == 1:
            return None, None, parts[0]
        if len(parts) == 2:
            return parts[0][:64], None, parts[1]
        # 3+ parts (e.g. usn:pw:cookie) -> first is username, middle is password, last is cookie
        pw = sep.join(parts[1:-1]).strip()
        return parts[0][:64], (pw[:256] if pw else None), parts[-1]

    if len(line) < 8:
        return None
    return None, None, line


@app.post("/api/accounts/bulk")
async def bulk_import_accounts(payload: AccountBulkImport, request: Request):
    user = _require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    if payload.vault_id is not None:
        _check_vault_access(user, db.get_vault(payload.vault_id))

    parsed_rows: list[tuple[str | None, str | None, str]] = []
    for raw in payload.raw_lines.splitlines():
        parsed = parse_account_line(raw)
        if not parsed:
            continue
        label, password, cookie = parsed
        if len(cookie) < 5:
            continue
        parsed_rows.append((label, password, cookie))

    if not parsed_rows:
        raise HTTPException(status_code=400, detail="No valid cookie lines found.")

    # Resolve real Roblox usernames concurrently for cookie-only lines
    sem = asyncio.Semaphore(16)

    async def _resolve_row(label: str | None, password: str | None, cookie: str) -> tuple[str, str | None, str, int | None, bool]:
        if label:
            return label, password, cookie, None, False
        async with sem:
            uname, r_uid = await asyncio.to_thread(resolve_roblox_username_from_cookie, cookie)
        if uname:
            return uname, password, cookie, r_uid, True
        fp = vault.fingerprint(cookie)
        return f"user_{fp[:6]}", password, cookie, None, False

    resolved = await asyncio.gather(*(_resolve_row(lbl, pw, ck) for lbl, pw, ck in parsed_rows))

    added = 0
    resolved_names = 0
    saved_passwords = 0
    for label, password, cookie, r_uid, was_valid in resolved:
        enc = vault.encrypt(cookie)
        enc_pw = vault.encrypt(password) if password else ""
        if enc_pw:
            saved_passwords += 1
        fp = vault.fingerprint(cookie)
        aid = db.add_account(
            label=label,
            group_name=payload.group_name.strip() or "Default",
            encrypted_cookie=enc,
            encrypted_password=enc_pw,
            cookie_fp=fp,
            is_spare=payload.is_spare,
            vault_id=payload.vault_id,
            user_id=uid,
        )
        if was_valid and r_uid:
            resolved_names += 1
            db.update_telemetry(aid, primary_metric=f"@{label} (UID {r_uid})", activity="Cookie Valid")
        added += 1

    fleet.push_event("success", f"Imported {added} accounts ({resolved_names} Roblox usernames resolved).")
    return {"added": added, "resolved_usernames": resolved_names, "saved_passwords": saved_passwords}


@app.post("/api/accounts/export-cookies")
async def export_account_cookies(payload: AccountCookieExport, request: Request):
    """Export decrypted cookies (cookie only or usn:pw:cookie) strictly for accounts owned by the authenticated caller."""
    user = _require_user(request)
    fmt = "usn_pw_cookie" if payload.format in ("usn_pw_cookie", "usn:pw:cookie") else "cookie"

    seen: set[int] = set()
    lines: list[str] = []
    missing_password = 0
    skipped = 0

    for raw_id in payload.account_ids:
        aid = int(raw_id)
        if aid in seen:
            continue
        seen.add(aid)
        acc = db.get_account_with_secret(aid)
        if not acc:
            skipped += 1
            continue
        _check_account_access(user, acc)
        enc_ck = str(acc.get("encrypted_cookie") or "")
        if not enc_ck or enc_ck == "REMOTE_MANAGED":
            skipped += 1
            continue
        try:
            cookie = vault.decrypt(enc_ck).strip()
        except Exception:
            skipped += 1
            continue
        if not cookie:
            skipped += 1
            continue

        if fmt == "usn_pw_cookie":
            enc_pw = str(acc.get("encrypted_password") or "")
            pw = ""
            if enc_pw:
                try:
                    pw = vault.decrypt(enc_pw).strip()
                except Exception:
                    pw = ""
            if not pw:
                missing_password += 1
            label = str(acc.get("label") or "").strip()
            lines.append(f"{label}:{pw}:{cookie}")
        else:
            lines.append(cookie)

    if not lines:
        raise HTTPException(status_code=400, detail="Tidak ada cookie valid yang bisa di-copy dari akun terpilih.")

    return {
        "ok": True,
        "format": fmt,
        "count": len(lines),
        "missing_password": missing_password,
        "skipped": skipped,
        "text": "\n".join(lines),
    }


@app.patch("/api/accounts/{account_id}")
async def patch_account(account_id: int, payload: AccountPatch, request: Request):
    user = _require_user(request)
    _check_account_access(user, db.get_account_with_secret(account_id))
    ok = False
    if payload.vault_id is not None:
        _check_vault_access(user, db.get_vault(payload.vault_id))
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
async def check_vault_cookies(request: Request, payload: CookieCheckRequest | None = None):
    """Validate stored non-demo cookies (all vaults or a single vault_id)."""
    user = _require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    vid = payload.vault_id if payload else None
    if vid is not None:
        _check_vault_access(user, db.get_vault(vid))
    return await fleet.check_all_cookies(vault_id=vid, user_id=uid)


@app.delete("/api/accounts/issues")
async def remove_issue_accounts(request: Request, vault_id: int | None = None):
    """Delete accounts currently flagged with status='issue' (optionally scoped to one vault)."""
    user = _require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    removed = 0
    for acc in db.list_accounts(user_id=uid):
        if acc["status"] == "issue" and (vault_id is None or acc.get("vault_id") == vault_id):
            await fleet.stop_account(acc["id"], silent=True)
            if db.delete_account(acc["id"]):
                removed += 1
    fleet.push_event("info", f"Menghapus {removed} akun bermasalah dari Folder.")
    return {"removed": removed}


# ---------- User Auth, License Keys & Owner Admin Endpoints ----------

@app.get("/api/auth/me")
async def get_auth_me(request: Request):
    needs_setup = db.count_users() == 0
    user = _get_current_user_optional(request)
    is_owner = bool(user and user.get("is_owner")) or _is_owner_request(request)
    return {
        "needs_setup": needs_setup,
        "authenticated": user is not None,
        "user": _public_user(user),
        "is_owner": is_owner,
        "role": "owner" if is_owner else ("member" if user else "guest"),
    }


@app.post("/api/auth/setup-owner")
async def setup_owner_account(payload: AuthLoginPayload, response: Response):
    if db.count_users() > 0:
        raise HTTPException(status_code=400, detail="Akun Owner sudah pernah dibuat. Silakan login biasa.")
    uname = payload.username.strip()
    if not USERNAME_RE.match(uname):
        raise HTTPException(status_code=400, detail="Username 3–32 karakter (huruf, angka, _, ., -).")
    pw_hash = hash_password(payload.password)
    uid = db.create_user(uname, pw_hash, role="owner", max_tabs=99999, expires_at=None)
    db.claim_legacy_data_for_owner(uid)
    user = db.get_user_by_id(uid)
    assert user is not None
    _set_session_cookie(response, user)
    fleet.push_event("success", f"Akun Owner '{uname}' berhasil dibuat!")
    return {"ok": True, "user": _public_user(user), "is_owner": True}


@app.post("/api/auth/register")
async def register_member(payload: AuthRegisterPayload, response: Response):
    if db.count_users() == 0:
        raise HTTPException(status_code=400, detail="Owner belum dibuat — buat akun Owner terlebih dahulu.")
    uname = payload.username.strip()
    email = payload.email.strip().lower()
    if not USERNAME_RE.match(uname):
        raise HTTPException(status_code=400, detail="Username 3–32 karakter (huruf, angka, _, ., -).")
    if not GMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Gunakan alamat Gmail (@gmail.com) yang valid.")
    if db.get_user_by_username(uname):
        raise HTTPException(status_code=400, detail="Username sudah dipakai.")
    if db.get_user_by_email(email):
        raise HTTPException(status_code=400, detail="Gmail sudah terdaftar.")
    pw_hash = hash_password(payload.password)
    uid = db.create_user(uname, pw_hash, role="member", max_tabs=0, expires_at=None, email=email)
    redeemed = None
    if payload.license_key.strip():
        try:
            redeemed = db.redeem_license_key(uid, payload.license_key.strip())
        except ValueError as exc:
            # Keep account created, report key error cleanly
            user = db.get_user_by_id(uid)
            assert user is not None
            _set_session_cookie(response, user)
            return {"ok": True, "user": _public_user(user), "is_owner": False, "key_warning": str(exc)}
    user = db.get_user_by_id(uid)
    assert user is not None
    _set_session_cookie(response, user)
    fleet.push_event("info", f"Customer baru '{uname}' ({email}) mendaftar.")
    return {"ok": True, "user": _public_user(user), "is_owner": False, "redeemed": redeemed}


@app.post("/api/auth/login")
async def login_user(payload: AuthLoginPayload, response: Response):
    user = db.get_user_by_login(payload.username.strip())
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Username/Gmail atau password salah.")
    if user.get("is_banned"):
        raise HTTPException(status_code=403, detail="Akun ini sedang dinonaktifkan oleh Owner.")
    _set_session_cookie(response, user)
    return {"ok": True, "user": _public_user(user), "is_owner": user["is_owner"]}


@app.post("/api/auth/logout")
async def logout_user(response: Response):
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(key=OWNER_COOKIE_NAME, path="/")
    return {"ok": True}


@app.post("/api/auth/redeem")
async def redeem_key_api(payload: RedeemKeyPayload, request: Request):
    user = _require_user(request)
    if user["id"] <= 0:
        raise HTTPException(status_code=400, detail="Akun Owner sudah unlimited.")
    try:
        res = db.redeem_license_key(user["id"], payload.code)
        fleet.push_event("success", f"User '{user['username']}' redeem key +{res['added_tabs']} tabs ({res['duration_days']} hari).")
        return {"ok": True, **res, "user": _public_user(db.get_user_by_id(user["id"]))}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/admin/users")
async def admin_list_users(request: Request):
    _require_owner(request)
    return {"users": db.list_users_admin()}


@app.patch("/api/admin/users/{target_uid}")
async def admin_update_user(target_uid: int, payload: AdminUserUpdatePayload, request: Request):
    owner = _require_owner(request)
    if target_uid == owner.get("id") and payload.is_banned:
        raise HTTPException(status_code=400, detail="Tidak bisa ban akun Owner sendiri.")
    ok = db.update_user_admin(
        target_uid,
        max_tabs=payload.max_tabs,
        extend_days=payload.extend_days,
        clear_expiry=payload.clear_expiry,
        is_banned=payload.is_banned,
    )
    if not ok:
        raise HTTPException(status_code=404, detail="User tidak ditemukan")
    fleet.push_event("info", f"[Owner] Update kuota/status User #{target_uid}.")
    return {"ok": True}


@app.get("/api/admin/keys")
async def admin_list_keys(request: Request):
    _require_owner(request)
    return {"keys": db.list_license_keys()}


@app.post("/api/admin/keys")
async def admin_create_keys(payload: AdminKeyCreatePayload, request: Request):
    _require_owner(request)
    created = db.create_license_keys(
        tabs=payload.tabs,
        duration_days=payload.duration_days,
        count=payload.count,
        note=payload.note,
    )
    fleet.push_event("success", f"[Owner] Membuat {len(created)} License Key ({payload.tabs} tabs · {payload.duration_days} hari).")
    return {"keys": created}


@app.delete("/api/admin/keys/{key_id}")
async def admin_delete_key(key_id: int, request: Request):
    _require_owner(request)
    if not db.delete_license_key(key_id):
        raise HTTPException(status_code=400, detail="Key tidak ditemukan atau sudah dipakai.")
    return {"ok": True}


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
    return {"ok": True, "is_owner": True, "role": "owner"}


@app.post("/api/auth/owner-logout")
async def owner_logout(response: Response):
    response.delete_cookie(key=OWNER_COOKIE_NAME, path="/")
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"ok": True, "is_owner": False, "role": "guest"}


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
            scripts = db.list_scripts() if payload.mode == "animepixel" else []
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
async def create_vault_api(payload: VaultPayload, request: Request):
    user = _require_user(request)
    try:
        vid = db.save_vault(
            name=payload.name,
            game_id=payload.game_id,
            color=payload.color,
            proxy_group=payload.proxy_group,
            proxy_mode=payload.proxy_mode,
            proxy_countries=payload.proxy_countries,
            notes=payload.notes,
            user_id=user["id"] if user["id"] > 0 else None,
        )
        fleet.push_event("success", f"Folder baru '{payload.name}' dibuat ({payload.proxy_mode} proxy).")
        return {"id": vid}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.put("/api/vaults/{vault_id}")
async def update_vault_api(vault_id: int, payload: VaultPayload, request: Request):
    user = _require_user(request)
    _check_vault_access(user, db.get_vault(vault_id))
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
async def delete_vault_api(vault_id: int, request: Request, delete_accounts: bool = False):
    user = _require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    _check_vault_access(user, db.get_vault(vault_id))
    vaults = db.list_vaults(user_id=uid)
    if len(vaults) <= 1:
        raise HTTPException(status_code=400, detail="Minimal harus tersisa 1 Folder.")
    if not db.delete_vault(vault_id, delete_accounts_inside=delete_accounts):
        raise HTTPException(status_code=404, detail="Folder tidak ditemukan")
    fleet.push_event("info", f"Folder #{vault_id} dihapus.")
    return {"ok": True}


@app.delete("/api/accounts/{account_id}")
async def remove_account(account_id: int, request: Request):
    user = _require_user(request)
    _check_account_access(user, db.get_account_with_secret(account_id))
    await fleet.stop_account(account_id, silent=True)
    ok = db.delete_account(account_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Akun tidak ditemukan")
    return {"ok": True}


@app.post("/api/accounts/{account_id}/stop")
async def stop_single_account(account_id: int, request: Request):
    user = _require_user(request)
    _check_account_access(user, db.get_account_with_secret(account_id))
    if account_id in fleet._remote_account_ids or fleet.has_online_remote_node():
        fleet.enqueue_remote_stop(account_id)
    await fleet.stop_account(account_id)
    return {"ok": True}


@app.post("/api/accounts/{account_id}/restart")
async def restart_single_account(account_id: int, request: Request):
    user = _require_user(request)
    acc = _check_account_access(user, db.get_account_with_secret(account_id))
    is_owner = bool(user.get("is_owner"))
    if not is_owner:
        if user.get("is_expired"):
            raise HTTPException(status_code=403, detail="Masa sewa tab kamu sudah berakhir. Hubungi Owner untuk perpanjang.")
        max_tabs = int(user.get("max_tabs") or 0)
        if max_tabs <= 0:
            raise HTTPException(status_code=403, detail="Kuota tab kamu masih 0. Hubungi Owner untuk mengaktifkan paket tab.")
        own_accounts = db.list_accounts(user_id=user["id"])
        currently_active = sum(
            1 for a in own_accounts if a["status"] in ("running", "joining", "waiting") and a["id"] != account_id
        )
        if currently_active >= max_tabs:
            raise HTTPException(status_code=403, detail=f"Kuota tab maksimal ({max_tabs} tabs) sudah terpakai semua.")
    profile_id = acc.get("profile_id")
    if not profile_id:
        profiles = db.list_profiles()
        if not profiles:
            raise HTTPException(status_code=400, detail="Belum ada Launch Profile.")
        profile_id = profiles[0]["id"]
    dry_run = bool(acc.get("is_demo"))
    if not dry_run and fleet.has_online_remote_node() and (
        not is_owner or account_id in fleet._remote_account_ids or detect_rove_binary() is None
    ):
        fleet.enqueue_remote_stop(account_id)
        fleet.enqueue_remote_launch([account_id], profile_id)
        return {"ok": True, "target": "remote"}
    if not dry_run and (account_id in fleet._naath_account_ids or detect_rove_binary() is None) and detect_naath_engine_binary() is not None:
        await fleet.launch_naath_engine_fleet([account_id], profile_id)
        return {"ok": True, "target": "naath-engine"}
    if not dry_run and detect_rove_binary() is None:
        raise HTTPException(status_code=400, detail="Binary worker lokal belum tersedia & belum ada VPS Worker online.")
    await fleet.start_single(account_id, profile_id, dry_run=dry_run)
    fleet.push_event("info", f"Restart tab {acc['label']}.", account_id)
    return {"ok": True, "target": "local"}


@app.get("/api/accounts/{account_id}/logs")
async def get_account_logs(account_id: int, request: Request):
    user = _require_user(request)
    acc = _check_account_access(user, db.get_account_with_secret(account_id))
    return {
        "account_id": account_id,
        "label": acc["label"],
        "status": acc["status"],
        "last_error": acc["last_error"],
        "logs": fleet.get_logs(account_id),
    }


@app.post("/api/scripts")
async def create_script(payload: ScriptPayload, request: Request):
    _require_owner(request)
    try:
        sid = db.save_script(payload.name.strip(), payload.description.strip(), payload.code)
        fleet.push_event("info", f"Skrip '{payload.name}' disimpan.")
        return {"id": sid}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.put("/api/scripts/{script_id}")
async def update_script(script_id: int, payload: ScriptPayload, request: Request):
    _require_owner(request)
    if not db.get_script(script_id):
        raise HTTPException(status_code=404, detail="Skrip tidak ditemukan")
    db.save_script(payload.name.strip(), payload.description.strip(), payload.code, script_id=script_id)
    fleet.push_event("info", f"Skrip '{payload.name}' diperbarui.")
    return {"ok": True}


@app.delete("/api/scripts/{script_id}")
async def remove_script(script_id: int, request: Request):
    _require_owner(request)
    if not db.delete_script(script_id):
        raise HTTPException(status_code=404, detail="Skrip tidak ditemukan")
    return {"ok": True}


@app.put("/api/admin/folder-script")
async def assign_folder_script_api(payload: FolderScriptPayload, request: Request):
    """Owner-only: assign any script (or 0 = No Script Pure AFK) to a specific folder or default profile."""
    _require_owner(request)
    script_name = "Default (Follow Profile)"
    if payload.script_id == 0:
        script_name = "No Script (Pure AFK)"
    elif payload.script_id is not None:
        sc = db.get_script(int(payload.script_id))
        if not sc:
            raise HTTPException(status_code=404, detail="Script tidak ditemukan.")
        script_name = sc["name"]

    if payload.vault_id is not None:
        v = db.get_vault(int(payload.vault_id))
        if not v:
            raise HTTPException(status_code=404, detail="Folder tidak ditemukan.")
        db.set_vault_script(int(payload.vault_id), payload.script_id)
        fleet.push_event(
            "success",
            f"[Owner] Script folder '{v['name']}' diatur ke '{script_name}' (live hot-reload aktif).",
        )
        return {"ok": True, "scope": "folder", "vault_id": int(payload.vault_id), "script_id": payload.script_id}

    target_pid = payload.profile_id
    if target_pid is None:
        profs = db.list_profiles()
        if not profs:
            raise HTTPException(status_code=404, detail="Profile default tidak ditemukan.")
        target_pid = int(profs[0]["id"])
    prof = db.get_profile(int(target_pid))
    if not prof:
        raise HTTPException(status_code=404, detail="Profile tidak ditemukan.")
    profile_sid = None if payload.script_id == 0 else payload.script_id
    db.set_profile_script(int(target_pid), profile_sid)
    fleet.push_event(
        "success",
        f"[Owner] Script default profile '{prof['name']}' diatur ke '{script_name}' (live hot-reload aktif).",
    )
    return {"ok": True, "scope": "profile", "profile_id": int(target_pid), "script_id": profile_sid}


@app.post("/api/profiles")
async def create_profile(payload: ProfilePayload, request: Request):
    _require_owner(request)
    try:
        pid = db.save_profile(payload.model_dump())
        fleet.push_event("info", f"Profile '{payload.name}' dibuat.")
        return {"id": pid}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.put("/api/profiles/{profile_id}")
async def update_profile(profile_id: int, payload: ProfilePayload, request: Request):
    _require_owner(request)
    if not db.get_profile(profile_id):
        raise HTTPException(status_code=404, detail="Profile tidak ditemukan")
    db.save_profile(payload.model_dump(), profile_id=profile_id)
    fleet.push_event("info", f"Profile '{payload.name}' diperbarui.")
    return {"ok": True}


@app.delete("/api/profiles/{profile_id}")
async def remove_profile(profile_id: int, request: Request):
    _require_owner(request)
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
    user = _require_user(request)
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
            user_id=user["id"] if (pool_type == "custom" and user["id"] > 0) else None,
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
async def test_proxies_api(request: Request, payload: ProxyTestRequest | None = None):
    user = _require_user(request)
    pids = payload.proxy_ids if payload else None
    ptype = payload.pool_type if payload else None
    if ptype == "smart" and not user.get("is_owner"):
        _require_owner(request)
    if not user.get("is_owner"):
        # Scope test to this user's own custom proxies
        own_ids = {p["id"] for p in db.list_proxies(include_secret=False, pool_type="custom", user_id=user["id"])}
        pids = [i for i in pids if i in own_ids] if pids else list(own_ids)
        ptype = "custom"
    return await fleet.test_proxies(proxy_ids=pids, pool_type=ptype)


@app.post("/api/proxies/spread")
async def spread_proxies_api(request: Request, payload: ProxySpreadRequest | None = None):
    user = _require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    vid = payload.vault_id if payload else None
    if vid is not None:
        _check_vault_access(user, db.get_vault(vid))
    return fleet.spread_accounts_evenly(vault_id=vid, user_id=uid)


@app.post("/api/proxies/{proxy_id}/rotate")
async def rotate_proxy_api(proxy_id: int, request: Request):
    user = _require_user(request)
    p = db.get_proxy(proxy_id)
    if not p:
        raise HTTPException(status_code=404, detail="Proxy tidak ditemukan")
    if p.get("pool_type") == "smart" or p.get("external_id"):
        _require_owner(request)
    elif not user.get("is_owner") and p.get("user_id") != user["id"]:
        raise HTTPException(status_code=403, detail="Akses proxy ditolak.")
    if p.get("external_id"):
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
    user = _require_user(request)
    p = db.get_proxy(proxy_id)
    if not p:
        raise HTTPException(status_code=404, detail="Proxy tidak ditemukan")
    if p.get("pool_type") == "smart":
        _require_owner(request)
    elif not user.get("is_owner") and p.get("user_id") != user["id"]:
        raise HTTPException(status_code=403, detail="Akses proxy ditolak.")
    db.toggle_proxy(proxy_id, payload.enabled)
    return {"ok": True}


@app.delete("/api/proxies/{proxy_id}")
async def remove_proxy(proxy_id: int, request: Request):
    user = _require_user(request)
    p = db.get_proxy(proxy_id)
    if not p:
        raise HTTPException(status_code=404, detail="Proxy tidak ditemukan")
    if p.get("pool_type") == "smart":
        _require_owner(request)
    elif not user.get("is_owner") and p.get("user_id") != user["id"]:
        raise HTTPException(status_code=403, detail="Akses proxy ditolak.")
    db.delete_proxy(proxy_id)
    return {"ok": True}


@app.delete("/api/proxies")
async def remove_all_proxies(request: Request, pool_type: str | None = None):
    user = _require_user(request)
    if pool_type != "custom":
        _require_owner(request)
    uid = user["id"] if (pool_type == "custom" and user["id"] > 0) else None
    removed = db.clear_proxies(pool_type=pool_type, user_id=uid)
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
async def set_premium_fallback_api(payload: PremiumFallbackPayload, request: Request):
    _require_owner(request)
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


# ---------- Smart Proxy Residential Sticky Gateway Endpoints (Owner Only) ----------

@app.post("/api/smart-proxy/config")
async def save_smart_gateway_api(payload: PremiumGatewayPayload, request: Request):
    _require_owner(request)
    existing = db.get_provider_config("smart_gateway")
    prev_meta = (existing or {}).get("meta") or {}
    tpl = payload.template_url.strip()

    if tpl:
        sample = expand_gateway_template(tpl, 1, "t1", payload.default_country or "ID", payload.session_ttl_min)
        try:
            display_host, _ = mask_proxy_display(sample)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Format Gateway Template tidak valid: {exc}")
        enc_secret = vault.encrypt(tpl)
    elif existing and existing.get("encrypted_secret"):
        enc_secret = existing["encrypted_secret"]
        display_host = prev_meta.get("display_host", "")
    else:
        raise HTTPException(status_code=400, detail="Masukkan URL Smart Proxy Gateway Template dulu.")

    meta = {
        **prev_meta,
        "provider_name": payload.provider_name.strip() or "FlameProxies Residential",
        "display_host": display_host,
        "default_country": (payload.default_country or "ID").strip().upper(),
        "session_ttl_min": payload.session_ttl_min,
        "quota_gb": payload.quota_gb,
        "cost_per_gb": payload.cost_per_gb,
        "depletion_mode": "pause",
        "bytes_used": int(prev_meta.get("bytes_used") or 0),
    }
    db.save_provider_config("smart_gateway", enc_secret, meta)
    fleet.push_event("success", f"[Owner] Smart Proxy Gateway '{meta['provider_name']}' disimpan ({meta['default_country']}).")
    return {"ok": True, "display_host": display_host}


@app.post("/api/smart-proxy/test")
async def test_smart_gateway_api(request: Request):
    _require_owner(request)
    cfg = db.get_provider_config("smart_gateway")
    if not cfg or not cfg.get("encrypted_secret"):
        raise HTTPException(status_code=400, detail="Smart Proxy Gateway belum dikonfigurasi.")
    meta = cfg.get("meta") or {}
    tpl = vault.decrypt(cfg["encrypted_secret"])
    cc = meta.get("default_country") or "ID"
    ttl = int(meta.get("session_ttl_min") or 1440)
    sample = expand_gateway_template(tpl, 999, secrets.token_hex(2), cc, ttl)
    res = await test_proxy_health(sample, timeout=15.0)
    if res["ok"]:
        meta["last_ping_ms"] = res["ping_ms"]
        meta["last_exit_ip"] = res["exit_ip"]
        meta["last_country"] = res["country"] or cc
        db.save_provider_config("smart_gateway", cfg["encrypted_secret"], meta)
        fleet.push_event("success", f"Smart Proxy OK! {meta['last_country']} · {round(res['ping_ms'])} ms ({res['exit_ip']})")
    else:
        fleet.push_event("error", f"Smart Proxy test gagal: {res['error']}")
    return res


@app.delete("/api/smart-proxy/config")
async def delete_smart_gateway_api(request: Request):
    _require_owner(request)
    db.delete_provider_config("smart_gateway")
    fleet.push_event("info", "[Owner] Smart Proxy Gateway dihapus.")
    return {"ok": True}


@app.post("/api/smart-proxy/select-region")
async def select_smart_region_api(payload: dict[str, Any], request: Request):
    """Allow any user to pick Auto or specific Country/Region(s) for their own folder(s) on free Smart Proxy."""
    user = _require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    vault_id = payload.get("vault_id")
    mode = "countries" if payload.get("mode") == "countries" else "smart"
    raw_cc = payload.get("countries") or []
    countries = [str(c).strip().upper() for c in raw_cc if str(c).strip()][:12]
    if mode == "countries" and not countries:
        mode = "smart"

    user_vaults = db.list_vaults(user_id=uid)
    targets = [v for v in user_vaults if vault_id is None or int(v["id"]) == int(vault_id)]
    if not targets:
        raise HTTPException(status_code=404, detail="Folder tidak ditemukan.")

    import json as _json
    with db.get_conn() as conn:
        for v in targets:
            conn.execute(
                "UPDATE vaults SET proxy_mode = ?, proxy_countries_json = ? WHERE id = ?",
                (mode, _json.dumps(countries), int(v["id"])),
            )
    return {"ok": True, "updated": len(targets), "mode": mode, "countries": countries}


def _validate_vault_scope(vault_id: int | None, uid: int | None) -> tuple[int | None, str]:
    if vault_id is None:
        return None, "Global Default"
    v = db.get_vault(int(vault_id))
    if not v:
        raise HTTPException(404, "Folder tidak ditemukan.")
    if uid is not None and v.get("user_id") not in (None, uid):
        raise HTTPException(403, "Folder bukan milik akun ini.")
    return int(vault_id), v.get("name") or f"Folder #{vault_id}"


@app.get("/api/game-settings")
async def get_game_settings_api(request: Request, vault_id: int | None = None):
    user = _require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    vid, _ = _validate_vault_scope(vault_id, uid)
    return db.get_game_settings(user_id=uid, vault_id=vid)


@app.put("/api/game-settings")
async def update_game_settings_api(payload: dict[str, Any], request: Request, vault_id: int | None = None):
    user = _require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    vid, vname = _validate_vault_scope(vault_id, uid)
    saved = db.save_game_settings(payload, user_id=uid, vault_id=vid)
    fleet.push_event("success", f"Game Settings disimpan untuk {vname} (auto-apply ~12s ke tab aktif).")
    return saved


@app.post("/api/game-settings/reset")
async def reset_game_settings_api(request: Request, vault_id: int | None = None, inherit_global: bool = False):
    import copy
    user = _require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    vid, vname = _validate_vault_scope(vault_id, uid)
    if vid is not None and inherit_global:
        db.delete_vault_game_settings(vid)
        saved = db.get_game_settings(user_id=uid, vault_id=None)
        fleet.push_event("info", f"Game Settings folder {vname} dikembalikan mengikuti Global Default.")
        return saved
    defaults = copy.deepcopy(db.DEFAULT_GAME_SETTINGS)
    saved = db.save_game_settings(defaults, user_id=uid, vault_id=vid)
    fleet.push_event("info", f"Game Settings untuk {vname} di-reset ke default.")
    return saved


@app.post("/api/fleet/start")
async def start_fleet(payload: FleetStartRequest, request: Request):
    user = _require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    accounts = db.list_accounts(user_id=uid)
    own_id_set = {a["id"] for a in accounts}
    if payload.account_ids:
        target_ids = [aid for aid in payload.account_ids if aid in own_id_set]
    elif payload.vault_id is not None:
        _check_vault_access(user, db.get_vault(payload.vault_id))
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

    # Enforce per-user Tab Quota & Subscription Expiry for Members
    is_owner = bool(user.get("is_owner"))
    if not is_owner and not payload.dry_run:
        if user.get("is_expired"):
            raise HTTPException(status_code=403, detail="Masa sewa tab kamu sudah berakhir. Hubungi Owner untuk perpanjang.")
        max_tabs = int(user.get("max_tabs") or 0)
        if max_tabs <= 0:
            raise HTTPException(status_code=403, detail="Kuota tab kamu masih 0. Hubungi Owner untuk mengaktifkan paket tab.")
        currently_active = sum(
            1 for a in accounts if a["status"] in ("running", "joining", "waiting") and a["id"] not in target_ids
        )
        allowed_new = max(0, max_tabs - currently_active)
        if allowed_new <= 0:
            raise HTTPException(status_code=403, detail=f"Kuota tab maksimal ({max_tabs} tabs) sudah terpakai semua.")
        if len(target_ids) > allowed_new:
            target_ids = target_ids[:allowed_new]

    # Members always auto-route to online VPS Cluster workers (never exposing or overloading Master when workers exist)
    effective_target = payload.target if is_owner else ("remote" if fleet.has_online_remote_node() else "local")

    try:
        if not payload.dry_run and effective_target == "naath-engine":
            return await fleet.launch_naath_engine_fleet(target_ids, payload.profile_id)
        use_remote = (
            not payload.dry_run
            and (
                effective_target == "remote"
                or (effective_target == "auto" and fleet.has_online_remote_node())
            )
        )
        if use_remote:
            return fleet.enqueue_remote_launch(target_ids, payload.profile_id)
        if not payload.dry_run and effective_target == "auto" and detect_naath_engine_binary() is not None:
            return await fleet.launch_naath_engine_fleet(target_ids, payload.profile_id)
        return await fleet.launch_accounts(target_ids, payload.profile_id, dry_run=payload.dry_run)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/fleet/stop")
async def stop_fleet(request: Request):
    user = _require_user(request)
    if user.get("is_owner"):
        if fleet.has_online_remote_node() or fleet._remote_account_ids:
            fleet.enqueue_remote_stop(None)
        stopped = await fleet.stop_all()
        return {"stopped": stopped}
    # Non-owner: stop ONLY this user's accounts
    own_accounts = db.list_accounts(user_id=user["id"])
    stopped = 0
    for a in own_accounts:
        aid = a["id"]
        if aid in fleet._remote_account_ids:
            fleet.enqueue_remote_stop(aid)
        await fleet.stop_account(aid, silent=True)
        stopped += 1
    return {"stopped": stopped}


@app.post("/api/fleet/demo")
async def spawn_demo_fleet(payload: DemoSpawnRequest, request: Request):
    """Create & optionally start simulated tabs to preview Dot-Matrix & TrackStats safely."""
    _require_owner(request)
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
    prefixes = ["naath_tab", "farm_bot", "afk_node"]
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
async def clear_demo_fleet(request: Request):
    _require_owner(request)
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
        "failover_timeout_sec": int(fleet._remote_node_dead_timeout),
        "pending_failover_count": len(fleet._remote_pending_failover),
        "failover_migrations": fleet._remote_failover_count,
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
                activity = "Connected"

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


@app.get("/api/trade/status")
async def get_trade_status(request: Request):
    user = _require_user(request)
    return trade_hub.get_status(user["id"])


@app.get("/api/trade/quiet-server")
async def get_trade_quiet_server(request: Request, place_id: int = 127888232241302, count: int = 1):
    _require_user(request)
    want = max(1, min(50, int(count or 1)))
    srvs = await asyncio.to_thread(find_quiet_public_servers, int(place_id), want)
    if not srvs:
        raise HTTPException(status_code=404, detail="No quiet public server found right now. Try again or paste a Job ID.")
    first = dict(srvs[0])
    first["servers"] = srvs
    return first


@app.get("/api/trade/resolve-banker")
async def resolve_trade_banker_api(request: Request, q: str = ""):
    _require_user(request)
    if not (q or "").strip():
        raise HTTPException(status_code=400, detail="Masukkan minimal 1 username atau User ID Roblox.")
    try:
        resolved = await asyncio.to_thread(resolve_roblox_bankers, [q])
        return {"bankers": resolved}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/trade/start")
async def start_trade_sweep(payload: TradeSweepStartPayload, request: Request):
    user = _require_user(request)
    if user.get("is_expired") and not user.get("is_owner"):
        raise HTTPException(status_code=403, detail="Subscription expired. Please renew to run Auto-Trade.")

    raw_recs: list[int] = []
    if payload.receiver_account_ids:
        raw_recs.extend(int(x) for x in payload.receiver_account_ids)
    elif payload.receiver_account_id is not None:
        raw_recs.append(int(payload.receiver_account_id))

    rec_ids: list[int] = []
    seen_rec: set[int] = set()
    for rid in raw_recs:
        if rid > 0 and rid not in seen_rec:
            acc = _check_account_access(user, db.get_account_with_secret(rid))
            seen_rec.add(acc["id"])
            rec_ids.append(acc["id"])

    ext_bankers = [str(x).strip() for x in (payload.external_bankers or []) if str(x).strip()]
    if not rec_ids and not ext_bankers:
        raise HTTPException(status_code=400, detail="Pilih minimal 1 akun Banker (Panel Account atau External Banker Username).")

    rec_id_set = set(rec_ids)
    uid_scope = user["id"] if int(user.get("id") or 0) > 0 else None

    sender_ids: list[int] = []
    if payload.sender_account_ids:
        for sid in payload.sender_account_ids:
            acc = _check_account_access(user, db.get_account_with_secret(int(sid)))
            if acc["id"] not in rec_id_set:
                sender_ids.append(acc["id"])
    else:
        if payload.vault_id is not None:
            _check_vault_access(user, db.get_vault(payload.vault_id))
        game_vault_ids: set[int] | None = None
        if payload.vault_id is None:
            matched_game = next(
                (g for g in db.list_games(include_disabled=True) if int(g.get("place_id") or 0) == int(payload.place_id)),
                None,
            )
            if matched_game:
                game_vault_ids = {
                    int(v["id"])
                    for v in db.list_vaults(user_id=uid_scope)
                    if int(v.get("game_id") or 0) == int(matched_game["id"])
                }
        accs = db.list_accounts(user_id=uid_scope)
        for a in accs:
            if a["id"] in rec_id_set:
                continue
            if payload.vault_id is not None and a.get("vault_id") != payload.vault_id:
                continue
            if game_vault_ids is not None and int(a.get("vault_id") or 0) not in game_vault_ids:
                continue
            sender_ids.append(a["id"])

    if not sender_ids:
        raise HTTPException(status_code=400, detail="Minimal 1 akun Sender (selain Banker yang dipilih) diperlukan.")

    farm_prof_id = payload.farm_profile_id
    if farm_prof_id is None and payload.resume_farming:
        profs = db.list_profiles()
        matched = next((p for p in profs if int(p.get("place_id") or 0) == int(payload.place_id)), None)
        if matched:
            farm_prof_id = matched["id"]
        elif profs:
            farm_prof_id = profs[0]["id"]

    try:
        is_owner = bool(user.get("is_owner"))
        res = await trade_hub.start_sweep(
            user_id=user["id"],
            receiver_account_ids=rec_ids,
            external_bankers=ext_bankers,
            sender_account_ids=sender_ids,
            place_id=payload.place_id,
            farm_profile_id=farm_prof_id,
            filters=payload.filters,
            batch_size=payload.batch_size,
            manual_job_id=payload.manual_job_id,
            resume_farming=payload.resume_farming,
            receiver_script_id=payload.receiver_script_id if is_owner else None,
            sender_script_id=payload.sender_script_id if is_owner else None,
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/trade/stop")
async def stop_trade_sweep(request: Request):
    user = _require_user(request)
    return await trade_hub.stop_sweep(user["id"])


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


def _verify_internal_hot_auth(request: Request, x_ingest_token: str | None) -> None:
    """Strictly allow localhost Rove workers presenting the local ingest token."""
    client_host = request.client.host if request.client else ""
    if client_host not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(status_code=403, detail="Localhost only")
    if not x_ingest_token or not secrets.compare_digest(x_ingest_token.strip(), fleet.ingest_token):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Ingest-Token")


_NO_SCRIPT_AFK_STUB = (
    "-- [NaathFarm] No Preset / Script (AFK Only) — all auto-farm loops paused cleanly\n"
    "local _naath_afk_alive = true\n"
    "_G.__NAATH_TEARDOWN = function() _naath_afk_alive = false end\n"
    "print('[TRACKSTATS] {\"primary\":\"AFK Only\",\"secondary\":\"No Script\",\"activity\":\"No Preset / Script\"}')\n"
)


@app.get("/api/internal/hot/check")
async def internal_hot_check(
    request: Request,
    script_id: int,
    user_id: int | None = None,
    vault_id: int | None = None,
    x_ingest_token: str | None = Header(default=None),
):
    """Return lightweight script + Game Settings version hashes for live hot-reload."""
    _verify_internal_hot_auth(request, x_ingest_token)
    eff_sid = db.resolve_effective_script_id(vault_id, script_id)
    gv = fleet.compute_settings_hash(user_id=user_id, vault_id=vault_id)
    if eff_sid == 0 or db.is_no_script_settings(user_id=user_id, vault_id=vault_id):
        return {"ok": True, "sv": "noscript_0", "gv": gv}
    script = db.get_script(eff_sid) if eff_sid is not None else None
    if not script:
        raise HTTPException(status_code=404, detail="Script not found")
    sv = fleet.compute_script_hash(f"{eff_sid}:{script['code']}")
    return {"ok": True, "sv": sv, "gv": gv}


@app.get("/api/internal/hot/pull")
async def internal_hot_pull(
    request: Request,
    script_id: int,
    user_id: int | None = None,
    vault_id: int | None = None,
    want: str = "both",
    x_ingest_token: str | None = Header(default=None),
):
    """Serve live NAATH_SETTINGS and/or updated Luau script code to local running Rove tabs."""
    _verify_internal_hot_auth(request, x_ingest_token)
    settings_lua = fleet._settings_luau_header(user_id=user_id, vault_id=vault_id)
    if want == "settings":
        return PlainTextResponse(settings_lua, media_type="text/plain; charset=utf-8")
    eff_sid = db.resolve_effective_script_id(vault_id, script_id)
    if eff_sid == 0 or db.is_no_script_settings(user_id=user_id, vault_id=vault_id):
        return PlainTextResponse(settings_lua + "\n" + _NO_SCRIPT_AFK_STUB, media_type="text/plain; charset=utf-8")
    script = db.get_script(eff_sid) if eff_sid is not None else None
    if not script:
        raise HTTPException(status_code=404, detail="Script not found")
    return PlainTextResponse(settings_lua + "\n" + script["code"], media_type="text/plain; charset=utf-8")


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


@app.get("/api/remote/hot/check")
async def remote_hot_check(
    script_id: int,
    user_id: int | None = None,
    vault_id: int | None = None,
    x_ingest_token: str | None = Header(default=None),
):
    """Authenticated version hash check for remote VPS worker Live Hot-Reload."""
    if not x_ingest_token or not secrets.compare_digest(x_ingest_token.strip(), fleet.ingest_token):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Ingest-Token")
    eff_sid = db.resolve_effective_script_id(vault_id, script_id)
    gv = fleet.compute_settings_hash(user_id=user_id, vault_id=vault_id)
    if eff_sid == 0 or db.is_no_script_settings(user_id=user_id, vault_id=vault_id):
        return {"ok": True, "sv": "noscript_0", "gv": gv}
    script = db.get_script(eff_sid) if eff_sid is not None else None
    if not script:
        raise HTTPException(status_code=404, detail="Script not found")
    sv = fleet.compute_script_hash(f"{eff_sid}:{script['code']}")
    return {"ok": True, "sv": sv, "gv": gv}


@app.get("/api/remote/hot/pull")
async def remote_hot_pull(
    script_id: int,
    user_id: int | None = None,
    vault_id: int | None = None,
    want: str = "both",
    x_ingest_token: str | None = Header(default=None),
):
    """Authenticated live NAATH_SETTINGS / Luau script pull for remote VPS worker Live Hot-Reload."""
    if not x_ingest_token or not secrets.compare_digest(x_ingest_token.strip(), fleet.ingest_token):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Ingest-Token")
    settings_lua = fleet._settings_luau_header(user_id=user_id, vault_id=vault_id)
    if want == "settings":
        return PlainTextResponse(settings_lua, media_type="text/plain; charset=utf-8")
    eff_sid = db.resolve_effective_script_id(vault_id, script_id)
    if eff_sid == 0 or db.is_no_script_settings(user_id=user_id, vault_id=vault_id):
        return PlainTextResponse(settings_lua + "\n" + _NO_SCRIPT_AFK_STUB, media_type="text/plain; charset=utf-8")
    script = db.get_script(eff_sid) if eff_sid is not None else None
    if not script:
        raise HTTPException(status_code=404, detail="Script not found")
    return PlainTextResponse(settings_lua + "\n" + script["code"], media_type="text/plain; charset=utf-8")


@app.post("/api/system/bench-naath")
async def bench_naath_engine(payload: BenchNaathRequest, request: Request):
    """Run the Pure-Rust single-process multi-session scale benchmark directly from the dashboard."""
    _require_owner(request)
    try:
        return await fleet.run_naath_benchmark(sessions=payload.sessions, seconds=payload.seconds)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal menjalankan benchmark: {exc}")


@app.post("/api/system/download-rove")
async def download_rove_binary(request: Request):
    """Download the official worker release binary for the current OS."""
    _require_owner(request)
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
            raise RuntimeError("Binary engine worker tidak ditemukan di dalam arsip rilis.")
        else:
            dest = target_dir / "rove"
            req = urllib.request.Request(ROVE_LINUX_URL, headers=req_headers)
            with urllib.request.urlopen(req, timeout=120) as resp:
                dest.write_bytes(resp.read())
            os.chmod(dest, 0o755)
            return str(dest)

    try:
        saved_path = await asyncio.to_thread(_download)
        fleet.push_event("success", f"Engine worker siap di {saved_path}")
        return {"ok": True, "path": saved_path, "release": ROVE_RELEASE_TAG}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal download engine worker: {exc}")


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    tok = ws.cookies.get(SESSION_COOKIE_NAME, "")
    user = parse_session_token(tok)
    if not user or user.get("is_banned"):
        await ws.close(code=4401)
        return
    await ws.accept()
    try:
        while True:
            fresh_user = db.get_user_by_id(user["id"])
            if not fresh_user or fresh_user.get("is_banned"):
                await ws.close(code=4403)
                return
            await ws.send_json(build_state_snapshot(fresh_user))
            await asyncio.sleep(1.0)
    except (WebSocketDisconnect, Exception):
        pass


if __name__ == "__main__":
    import uvicorn

    host = os.environ.get("ROVE_PANEL_HOST", "127.0.0.1")
    port = int(os.environ.get("ROVE_PANEL_PORT", "8080"))
    uvicorn.run("app:app", host=host, port=port, reload=False)
