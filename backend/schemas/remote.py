"""Remote VPS/Colab node ingestion schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class RemoteTabUpdate(BaseModel):
    account_id: int | None = None
    label: str = Field(min_length=1, max_length=64)
    group_name: str = Field(default="Colab", max_length=40)
    status: str = Field(default="running")
    primary: str | None = None
    secondary: str | None = None
    activity: str | None = None
    extra: dict[str, Any] | None = None
    ram_mb: float | None = None
    cpu_pct: float | None = None
    uptime_sec: int | None = None
    last_error: str | None = None
    logs: list[str] = Field(default_factory=list)


class RemotePushPayload(BaseModel):
    node_name: str = Field(default="Google Colab", max_length=64)
    cpus: int = 0
    ram_used_gb: float = 0.0
    ram_total_gb: float = 0.0
    active_tabs: int = 0
    tabs: list[RemoteTabUpdate] = Field(default_factory=list)
    proxy_bytes_delta: int = Field(default=0, ge=0)
    direct_cdn_bytes_delta: int = Field(default=0, ge=0)
    event_message: str | None = None
    event_level: str = "info"
