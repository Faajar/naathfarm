"""Proxy pool, URnetwork, SmartProxy, and Premium Gateway schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ProxyBulkImport(BaseModel):
    raw_lines: str
    group_name: str = Field(default="Default", max_length=40)
    pool_type: str = Field(default="custom", max_length=16)
    country: str = Field(default="", max_length=8)


class ProxyToggle(BaseModel):
    enabled: bool


class ProxyTestRequest(BaseModel):
    proxy_ids: list[int] | None = None
    pool_type: str | None = None


class ProxySpreadRequest(BaseModel):
    vault_id: int | None = None


class SmartRegionSelectPayload(BaseModel):
    vault_id: int | None = None
    mode: str = Field(default="smart", max_length=16)
    countries: list[str] = Field(default_factory=list)


class UrConnectPayload(BaseModel):
    api_key: str = ""
    auth_code: str = ""


class UrProvisionPayload(BaseModel):
    countries: list[str] = Field(default_factory=lambda: ["AUTO"])
    count_per_country: int = Field(default=1, ge=1, le=20)
    protocol: str = Field(default="socks5h", max_length=16)
    residential_only: bool = True
    unique_exit: bool = True


class PremiumGatewayPayload(BaseModel):
    provider_name: str = Field(default="Residential Gateway", max_length=64)
    template_url: str = Field(default="", max_length=500)
    default_country: str = Field(default="SG", max_length=32)
    session_ttl_min: int = Field(default=60, ge=10, le=1440)
    quota_gb: float = Field(default=0.0, ge=0.0, le=100000.0)
    cost_per_gb: float = Field(default=0.70, ge=0.0, le=50.0)
    depletion_mode: str = Field(default="fallback_standard", max_length=24)


class PremiumTopupPayload(BaseModel):
    add_gb: float = Field(ge=0.0, le=100000.0)
    reset_used: bool = False


class PremiumFallbackPayload(BaseModel):
    depletion_mode: str = Field(default="fallback_standard", max_length=24)


class CaptchaSolverPayload(BaseModel):
    """Roblox captchav2 solver config (owner-only). api_key is stored AES-256-GCM."""

    enabled: bool = False
    backend: str = Field(default="robloxsolver", max_length=32)
    solver_url: str = Field(default="https://api.robloxsolver.com", max_length=300)
    api_key: str = Field(default="", max_length=300)
