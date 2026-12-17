"""Global and per-folder Game Settings routes."""

from __future__ import annotations

import copy
from typing import Any

from fastapi import APIRouter, Request

from backend.dependencies import require_user, validate_vault_scope
from backend.runtime import get_runtime
import db

router = APIRouter(prefix="/api/game-settings", tags=["game-settings"])


@router.get("")
async def get_game_settings_api(request: Request, vault_id: int | None = None) -> dict[str, Any]:
    user = require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    vid, _ = validate_vault_scope(vault_id, uid, is_owner=bool(user.get("is_owner")))
    return db.get_game_settings(user_id=uid, vault_id=vid)


@router.put("")
async def update_game_settings_api(
    payload: dict[str, Any],
    request: Request,
    vault_id: int | None = None,
) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    vid, vname = validate_vault_scope(vault_id, uid, is_owner=bool(user.get("is_owner")))
    saved = db.save_game_settings(payload, user_id=uid, vault_id=vid)
    rt.fleet.push_event("success", f"Game Settings disimpan untuk {vname} (auto-apply ~12s ke tab aktif).")
    return saved


@router.post("/reset")
async def reset_game_settings_api(
    request: Request,
    vault_id: int | None = None,
    inherit_global: bool = False,
) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    uid = user["id"] if user["id"] > 0 else None
    vid, vname = validate_vault_scope(vault_id, uid, is_owner=bool(user.get("is_owner")))
    if vid is not None and inherit_global:
        db.delete_vault_game_settings(vid)
        saved = db.get_game_settings(user_id=uid, vault_id=None)
        rt.fleet.push_event("info", f"Game Settings folder {vname} dikembalikan mengikuti Global Default.")
        return saved
    defaults = copy.deepcopy(db.DEFAULT_GAME_SETTINGS)
    saved = db.save_game_settings(defaults, user_id=uid, vault_id=vid)
    rt.fleet.push_event("info", f"Game Settings untuk {vname} di-reset ke default.")
    return saved
