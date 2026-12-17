"""Global and per-folder Game Settings routes."""

from __future__ import annotations

import copy
from typing import Any

from fastapi import APIRouter, Request

from backend.dependencies import redact_owner_only_settings, require_user, validate_vault_scope
from backend.runtime import get_runtime
import db

router = APIRouter(prefix="/api/game-settings", tags=["game-settings"])


@router.get("")
async def get_game_settings_api(request: Request, vault_id: int | None = None) -> dict[str, Any]:
    user = require_user(request)
    is_owner = bool(user.get("is_owner"))
    uid = user["id"] if user["id"] > 0 else None
    vid, _ = validate_vault_scope(vault_id, uid, is_owner=is_owner)
    return redact_owner_only_settings(db.get_game_settings(user_id=uid, vault_id=vid), is_owner)


@router.put("")
async def update_game_settings_api(
    payload: dict[str, Any],
    request: Request,
    vault_id: int | None = None,
) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    is_owner = bool(user.get("is_owner"))
    uid = user["id"] if user["id"] > 0 else None
    vid, vname = validate_vault_scope(vault_id, uid, is_owner=is_owner)
    clean_payload = redact_owner_only_settings(payload, is_owner)
    saved = db.save_game_settings(clean_payload, user_id=uid, vault_id=vid)
    rt.fleet.push_event("success", f"Game Settings disimpan untuk {vname} (auto-apply ~12s ke tab aktif).")
    return redact_owner_only_settings(saved, is_owner)


@router.post("/reset")
async def reset_game_settings_api(
    request: Request,
    vault_id: int | None = None,
    inherit_global: bool = False,
) -> dict[str, Any]:
    rt = get_runtime()
    user = require_user(request)
    is_owner = bool(user.get("is_owner"))
    uid = user["id"] if user["id"] > 0 else None
    vid, vname = validate_vault_scope(vault_id, uid, is_owner=is_owner)
    if vid is not None and inherit_global:
        db.delete_vault_game_settings(vid)
        saved = db.get_game_settings(user_id=uid, vault_id=None)
        rt.fleet.push_event("info", f"Game Settings folder {vname} dikembalikan mengikuti Global Default.")
        return redact_owner_only_settings(saved, is_owner)
    defaults = copy.deepcopy(db.DEFAULT_GAME_SETTINGS)
    saved = db.save_game_settings(defaults, user_id=uid, vault_id=vid)
    rt.fleet.push_event("info", f"Game Settings untuk {vname} di-reset ke default.")
    return redact_owner_only_settings(saved, is_owner)
