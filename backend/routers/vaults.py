"""Folder (Vault) CRUD routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.dependencies import check_game_access, check_vault_access, require_user
from backend.runtime import get_runtime
from backend.schemas.vaults import VaultPayload
import db

router = APIRouter(prefix="/api/vaults", tags=["vaults"])


@router.post("")
async def create_vault_api(payload: VaultPayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    if payload.game_id is not None:
        check_game_access(user, db.get_game(payload.game_id))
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
        rt.fleet.push_event("success", f"Folder baru '{payload.name}' dibuat ({payload.proxy_mode} proxy).")
        return {"id": vid}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/{vault_id}")
async def update_vault_api(vault_id: int, payload: VaultPayload, request: Request) -> dict[str, Any]:
    user = require_user(request)
    check_vault_access(user, db.get_vault(vault_id))
    if payload.game_id is not None:
        check_game_access(user, db.get_game(payload.game_id))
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


@router.delete("/{vault_id}")
async def delete_vault_api(
    vault_id: int,
    request: Request,
    delete_accounts: bool = False,
) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    check_vault_access(user, db.get_vault(vault_id))
    vaults = db.list_vaults(user_id=uid)
    if len(vaults) <= 1:
        raise HTTPException(status_code=400, detail="Minimal harus tersisa 1 Folder.")
    if not db.delete_vault(vault_id, delete_accounts_inside=delete_accounts):
        raise HTTPException(status_code=404, detail="Folder tidak ditemukan")
    rt.fleet.push_event("info", f"Folder #{vault_id} dihapus.")
    return {"ok": True}
