"""Folder (vault) and owner folder-script assignment schemas.

Note (KI-02 documented in KNOWN_ISSUES.md): Restores `proxy_mode`, `proxy_countries`,
and `notes` to `VaultPayload` where `POST/PUT /api/vaults` reads them.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class VaultPayload(BaseModel):
    name: str = Field(min_length=1, max_length=48)
    game_id: int | None = None
    color: str = Field(default="#10b981", max_length=16)
    proxy_group: str = Field(default="Default", max_length=40)
    proxy_mode: str = Field(default="smart", max_length=20)
    proxy_countries: list[str] = Field(default_factory=list)
    notes: str = Field(default="", max_length=200)


class FolderScriptPayload(BaseModel):
    vault_id: int | None = None
    profile_id: int | None = None
    script_id: int | None = None
