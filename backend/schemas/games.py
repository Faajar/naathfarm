"""Game catalog schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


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
