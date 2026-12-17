"""Owner-only Game Catalog CRUD routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.dependencies import require_owner
from backend.runtime import get_runtime
from backend.schemas.games import GamePayload, GameTogglePayload
import db

router = APIRouter(prefix="/api/games", tags=["games"])


@router.post("")
async def create_game_api(payload: GamePayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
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
        rt.fleet.push_event(
            "success",
            f"[Owner] Game '{payload.name}' (Place {payload.place_id}) ditambahkan ke katalog.",
        )
        return {"id": gid, "profile_id": prof_id}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/{game_id}")
async def update_game_api(game_id: int, payload: GamePayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    existing = db.get_game(game_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Game tidak ditemukan")
    prof_id = (
        payload.default_profile_id
        if payload.default_profile_id is not None
        else existing.get("default_profile_id")
    )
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
    rt.fleet.push_event("info", f"[Owner] Game '{payload.name}' diperbarui.")
    return {"ok": True}


@router.patch("/{game_id}/toggle")
async def toggle_game_api(game_id: int, payload: GameTogglePayload, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    if not db.set_game_enabled(game_id, payload.enabled):
        raise HTTPException(status_code=404, detail="Game tidak ditemukan")
    rt.fleet.push_event(
        "info",
        f"[Owner] Game #{game_id} {'ditampilkan' if payload.enabled else 'disembunyikan'} dari user.",
    )
    return {"ok": True, "enabled": payload.enabled}


@router.delete("/{game_id}")
async def delete_game_api(game_id: int, request: Request) -> dict[str, Any]:
    rt = get_runtime()
    require_owner(request)
    if not db.delete_game(game_id):
        raise HTTPException(status_code=404, detail="Game tidak ditemukan")
    rt.fleet.push_event("info", f"[Owner] Game #{game_id} dihapus dari katalog.")
    return {"ok": True}
