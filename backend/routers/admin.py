"""Owner-only user management, license keys, and admin game catalog routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.dependencies import require_owner
from backend.runtime import get_runtime
from backend.schemas.auth import AdminKeyCreatePayload, AdminUserUpdatePayload
import db

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/users")
async def admin_list_users(request: Request) -> dict[str, Any]:
    require_owner(request)
    return {"users": db.list_users_admin()}


@router.patch("/users/{target_uid}")
async def admin_update_user(
    target_uid: int,
    payload: AdminUserUpdatePayload,
    request: Request,
) -> dict[str, Any]:
    rt = get_runtime()
    owner = require_owner(request)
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
    rt.fleet.push_event("info", f"[Owner] Update kuota/status User #{target_uid}.")
    return {"ok": True}


@router.get("/keys")
async def admin_list_keys(request: Request) -> dict[str, Any]:
    require_owner(request)
    return {"keys": db.list_license_keys()}


@router.post("/keys")
async def admin_create_keys(payload: AdminKeyCreatePayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    created = db.create_license_keys(
        tabs=payload.tabs,
        duration_days=payload.duration_days,
        count=payload.count,
        note=payload.note,
    )
    rt.fleet.push_event(
        "success",
        f"[Owner] Membuat {len(created)} License Key ({payload.tabs} tabs · {payload.duration_days} hari).",
    )
    return {"keys": created}


@router.delete("/keys/{key_id}")
async def admin_delete_key(key_id: int, request: Request) -> dict[str, Any]:
    require_owner(request)
    if not db.delete_license_key(key_id):
        raise HTTPException(status_code=400, detail="Key tidak ditemukan atau sudah dipakai.")
    return {"ok": True}


@router.get("/games")
async def list_admin_games(request: Request) -> dict[str, Any]:
    require_owner(request)
    return {"games": db.list_games(include_disabled=True)}
