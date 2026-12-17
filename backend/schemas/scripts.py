"""Luau script and launch profile schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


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
