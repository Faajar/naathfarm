"""Owner-only Launch Profiles CRUD routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.dependencies import require_owner
from backend.runtime import get_runtime
from backend.schemas.scripts import ProfilePayload
import db

router = APIRouter(prefix="/api/profiles", tags=["profiles"])


@router.post("")
async def create_profile(payload: ProfilePayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    try:
        pid = db.save_profile(payload.model_dump())
        rt.fleet.push_event("info", f"Profile '{payload.name}' dibuat.")
        return {"id": pid}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/{profile_id}")
async def update_profile(profile_id: int, payload: ProfilePayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    if not db.get_profile(profile_id):
        raise HTTPException(status_code=404, detail="Profile tidak ditemukan")
    db.save_profile(payload.model_dump(), profile_id=profile_id)
    rt.fleet.push_event("info", f"Profile '{payload.name}' diperbarui.")
    return {"ok": True}


@router.delete("/{profile_id}")
async def remove_profile(profile_id: int, request: Request) -> dict[str, Any]:
    require_owner(request)
    if not db.delete_profile(profile_id):
        raise HTTPException(status_code=404, detail="Profile tidak ditemukan")
    return {"ok": True}
