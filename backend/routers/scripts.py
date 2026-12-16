"""Owner-only Luau Scripts CRUD and per-folder active script override routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.dependencies import require_owner
from backend.runtime import get_runtime
from backend.schemas.scripts import ScriptPayload
from backend.schemas.vaults import FolderScriptPayload
import db

router = APIRouter(tags=["scripts"])


@router.post("/api/scripts")
async def create_script(payload: ScriptPayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    try:
        sid = db.save_script(payload.name.strip(), payload.description.strip(), payload.code)
        rt.fleet.push_event("info", f"Skrip '{payload.name}' disimpan.")
        return {"id": sid}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/api/scripts/{script_id}")
async def update_script(script_id: int, payload: ScriptPayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    if not db.get_script(script_id):
        raise HTTPException(status_code=404, detail="Skrip tidak ditemukan")
    db.save_script(payload.name.strip(), payload.description.strip(), payload.code, script_id=script_id)
    rt.fleet.push_event("info", f"Skrip '{payload.name}' diperbarui.")
    return {"ok": True}


@router.delete("/api/scripts/{script_id}")
async def remove_script(script_id: int, request: Request) -> dict[str, Any]:
    require_owner(request)
    if not db.delete_script(script_id):
        raise HTTPException(status_code=404, detail="Skrip tidak ditemukan")
    return {"ok": True}


@router.put("/api/admin/folder-script")
async def assign_folder_script_api(payload: FolderScriptPayload, request: Request) -> dict[str, Any]:
    """Owner-only: assign any script (or 0 = No Script Pure AFK) to a specific folder or default profile."""
    rt = get_runtime()
    require_owner(request)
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
        rt.fleet.push_event(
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
    rt.fleet.push_event(
        "success",
        f"[Owner] Script default profile '{prof['name']}' diatur ke '{script_name}' (live hot-reload aktif).",
    )
    return {"ok": True, "scope": "profile", "profile_id": int(target_pid), "script_id": profile_sid}
