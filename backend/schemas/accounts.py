"""Account vault & cookie management schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class AccountCreate(BaseModel):
    label: str = Field(min_length=1, max_length=64)
    group_name: str = Field(default="Default", max_length=40)
    vault_id: int | None = None
    cookie: str = Field(min_length=5)
    password: str = Field(default="", max_length=256)
    is_spare: bool = False


class AccountBulkImport(BaseModel):
    raw_lines: str
    group_name: str = Field(default="Default", max_length=40)
    vault_id: int | None = None
    is_spare: bool = False


class AccountCookieExport(BaseModel):
    account_ids: list[int] = Field(min_length=1, max_length=500)
    format: str = Field(default="cookie", max_length=24)


class AccountPatch(BaseModel):
    label: str | None = None
    group_name: str | None = None
    vault_id: int | None = None
    is_spare: bool | None = None


class CookieCheckRequest(BaseModel):
    vault_id: int | None = None
