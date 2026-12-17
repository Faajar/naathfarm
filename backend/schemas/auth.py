"""Authentication, license key, and admin user management schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class OwnerLoginPayload(BaseModel):
    owner_key: str = Field(min_length=1, max_length=200)


class AuthLoginPayload(BaseModel):
    username: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=6, max_length=128)


class AuthRegisterPayload(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    email: str = Field(min_length=6, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    license_key: str = Field(default="", max_length=64)


class RedeemKeyPayload(BaseModel):
    code: str = Field(min_length=4, max_length=64)


class AdminUserUpdatePayload(BaseModel):
    max_tabs: int | None = Field(default=None, ge=0, le=100000)
    extend_days: int | None = Field(default=None, ge=0, le=3650)
    clear_expiry: bool = False
    is_banned: bool | None = None


class AdminKeyCreatePayload(BaseModel):
    tabs: int = Field(default=100, ge=1, le=50000)
    duration_days: int = Field(default=7, ge=1, le=365)
    count: int = Field(default=1, ge=1, le=20)
    note: str = Field(default="", max_length=120)
