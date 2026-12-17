"""Fleet launch, demo simulation, and benchmark schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class FleetStartRequest(BaseModel):
    profile_id: int
    account_ids: list[int] | None = None
    group_name: str | None = None
    vault_id: int | None = None
    dry_run: bool = False
    include_flagged: bool = False
    target: str = Field(default="local")  # "local" | "remote" | "naath-engine" | "auto"


class BenchNaathRequest(BaseModel):
    sessions: int = Field(default=1200, ge=10, le=5000)
    seconds: int = Field(default=4, ge=2, le=30)


class DemoSpawnRequest(BaseModel):
    count: int = Field(default=48, ge=1, le=300)
    group_name: str = Field(default="Demo Fleet", max_length=40)
    auto_start: bool = True
