"""FastAPI authentication, RBAC, ownership, and ingest-token guard helpers."""

from __future__ import annotations

import hmac
import secrets
from typing import Any

from fastapi import HTTPException, Request

from backend.runtime import OWNER_COOKIE_NAME, SESSION_COOKIE_NAME, get_runtime
from backend.services.auth_service import parse_session_token
import db


def get_current_user_optional(request: Request) -> dict[str, Any] | None:
    """Resolve authenticated user from session cookie or CLI `X-Owner-Key` header."""
    rt = get_runtime()
    tok = request.cookies.get(SESSION_COOKIE_NAME, "")
    user = parse_session_token(tok)
    if user and not user.get("is_banned"):
        return user
    hdr = request.headers.get("X-Owner-Key", "").strip()
    if hdr and hmac.compare_digest(hdr, rt.owner_key):
        owners = [x for x in db.list_users_admin() if x["is_owner"]]
        if owners:
            return db.get_user_by_id(owners[0]["id"])
        return {
            "id": 0,
            "username": "Owner",
            "role": "owner",
            "is_owner": True,
            "max_tabs": 99999,
            "expires_at": None,
            "is_expired": False,
            "is_banned": False,
        }
    return None


def require_user(request: Request) -> dict[str, Any]:
    """Require any authenticated, non-banned user."""
    user = get_current_user_optional(request)
    if not user:
        raise HTTPException(status_code=401, detail="Silakan login terlebih dahulu.")
    if user.get("is_banned"):
        raise HTTPException(status_code=403, detail="Akun kamu sedang dinonaktifkan oleh Owner.")
    return user


def is_owner_request(request: Request) -> bool:
    """Return True if the request belongs to the Workspace Owner."""
    rt = get_runtime()
    user = get_current_user_optional(request)
    if user and user.get("is_owner"):
        return True
    cookie_val = request.cookies.get(OWNER_COOKIE_NAME, "")
    return bool(cookie_val and hmac.compare_digest(cookie_val, rt.owner_session_token))


def require_owner(request: Request) -> dict[str, Any]:
    """Require Workspace Owner privileges."""
    user = get_current_user_optional(request)
    if user and user.get("is_owner"):
        return user
    if is_owner_request(request):
        return {
            "id": 0,
            "username": "Owner",
            "role": "owner",
            "is_owner": True,
            "max_tabs": 99999,
            "expires_at": None,
            "is_expired": False,
            "is_banned": False,
        }
    raise HTTPException(status_code=403, detail="Akses ditolak: khusus Owner NaathFarm.")


def check_account_access(user: dict[str, Any], acc: dict[str, Any] | None) -> dict[str, Any]:
    """Verify the caller owns the account or is Owner."""
    if not acc:
        raise HTTPException(status_code=404, detail="Akun tidak ditemukan")
    if not user.get("is_owner") and acc.get("user_id") != user["id"]:
        raise HTTPException(status_code=403, detail="Akses akun ditolak.")
    return acc


def check_vault_access(user: dict[str, Any], vault_row: dict[str, Any] | None) -> dict[str, Any]:
    """Verify the caller owns the vault/folder or is Owner."""
    if not vault_row:
        raise HTTPException(status_code=404, detail="Vault tidak ditemukan")
    if not user.get("is_owner") and vault_row.get("user_id") != user["id"]:
        raise HTTPException(status_code=403, detail="Akses Vault ditolak.")
    return vault_row


def enforce_member_tab_quota(
    user: dict[str, Any],
    own_accounts: list[dict[str, Any]],
    excluded_account_ids: set[int],
) -> int:
    """Enforce subscription expiry and active tab-quota limits for non-Owner members.

    Returns the positive number of additional tabs the member is allowed to launch.
    """
    if user.get("is_expired"):
        raise HTTPException(
            status_code=403,
            detail="Masa sewa tab kamu sudah berakhir. Hubungi Owner untuk perpanjang.",
        )
    max_tabs = int(user.get("max_tabs") or 0)
    if max_tabs <= 0:
        raise HTTPException(
            status_code=403,
            detail="Kuota tab kamu masih 0. Hubungi Owner untuk mengaktifkan paket tab.",
        )
    currently_active = sum(
        1
        for a in own_accounts
        if a["status"] in ("running", "joining", "waiting") and a["id"] not in excluded_account_ids
    )
    allowed_new = max(0, max_tabs - currently_active)
    if allowed_new <= 0:
        raise HTTPException(
            status_code=403,
            detail=f"Kuota tab maksimal ({max_tabs} tabs) sudah terpakai semua.",
        )
    return allowed_new


def validate_vault_scope(
    vault_id: int | None,
    uid: int | None,
    *,
    is_owner: bool = False,
) -> tuple[int | None, str]:
    """Validate optional `vault_id` scope for Game Settings endpoints."""
    if vault_id is None:
        return None, "Global Default"
    vault_row = db.get_vault(int(vault_id))
    if not vault_row:
        raise HTTPException(status_code=404, detail="Folder tidak ditemukan.")
    owner_uid = vault_row.get("user_id")
    if is_owner:
        if uid is not None and owner_uid not in (None, uid):
            raise HTTPException(status_code=403, detail="Folder bukan milik akun ini.")
    elif uid is not None and owner_uid != uid:
        raise HTTPException(status_code=403, detail="Folder bukan milik akun ini.")
    return int(vault_id), vault_row.get("name") or f"Folder #{vault_id}"


CHOPTREE_PLACE_ID = 86473586185495


def is_owner_only_place(place_id: int | None) -> bool:
    """Return True if `place_id` is currently gated to Owner-only access (e.g., Chop a Tree)."""
    return int(place_id or 0) == CHOPTREE_PLACE_ID


def is_owner_only_game(game: dict[str, Any] | None) -> bool:
    """Return True if a game catalog row is currently gated to Owner-only access."""
    if not game:
        return False
    if is_owner_only_place(game.get("place_id")):
        return True
    text = f"{game.get('name') or ''} {game.get('slug') or ''}".lower()
    return "chop" in text and "tree" in text


def check_place_access(user: dict[str, Any], place_id: int | None) -> None:
    """Block non-Owner users from launching or trading on Owner-only places."""
    if not user.get("is_owner") and is_owner_only_place(place_id):
        raise HTTPException(status_code=403, detail="Fitur Chop a Tree saat ini khusus Owner.")


def check_game_access(user: dict[str, Any], game: dict[str, Any] | None) -> None:
    """Block non-Owner users from binding folders or actions to Owner-only games."""
    if not user.get("is_owner") and is_owner_only_game(game):
        raise HTTPException(status_code=403, detail="Fitur Chop a Tree saat ini khusus Owner.")


def redact_owner_only_settings(cfg: dict[str, Any] | None, is_owner: bool) -> dict[str, Any]:
    """Strip Owner-only Chop a Tree (`ct*`) setting keys for non-Owner members."""
    if not isinstance(cfg, dict):
        return {}
    if is_owner:
        return cfg
    out: dict[str, Any] = {}
    for sec, val in cfg.items():
        if isinstance(val, dict):
            out[sec] = {k: v for k, v in val.items() if not str(k).startswith("ct")}
        else:
            out[sec] = val
    return out


def verify_ingest_token(x_ingest_token: str | None) -> None:
    """Verify `X-Ingest-Token` header for remote worker & hot-reload calls."""
    rt = get_runtime()
    if not x_ingest_token or not secrets.compare_digest(x_ingest_token.strip(), rt.fleet.ingest_token):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Ingest-Token")


def verify_internal_hot_auth(request: Request, x_ingest_token: str | None) -> None:
    """Strictly allow localhost Rove workers presenting the local ingest token."""
    client_host = request.client.host if request.client else ""
    if client_host not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(status_code=403, detail="Localhost only")
    verify_ingest_token(x_ingest_token)
