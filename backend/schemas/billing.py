"""Pydantic request schemas for QRIS billing, flexible plans, and mutasi auto-activation."""

from __future__ import annotations

from pydantic import BaseModel, Field


class BillingConfigPayload(BaseModel):
    enabled: bool = True
    merchant_name: str = Field(default="NaathFarm", max_length=64)
    qris_static_payload: str = Field(default="", max_length=1024)
    clear_qris_payload: bool = False
    instructions: str = Field(default="", max_length=500)
    contact_note: str = Field(default="", max_length=160)
    use_unique_code: bool = True
    order_expiry_minutes: int = Field(default=30, ge=5, le=1440)
    custom_calc_enabled: bool = True
    custom_rate_per_10_tabs_7d: int = Field(default=20000, ge=1000, le=100_000_000)
    custom_normal_per_10_tabs_7d: int = Field(default=25000, ge=1000, le=100_000_000)
    custom_min_tabs: int = Field(default=10, ge=1, le=5000)
    custom_max_tabs: int = Field(default=500, ge=10, le=50000)
    custom_step_tabs: int = Field(default=10, ge=1, le=500)
    custom_30d_discount_pct: int = Field(default=10, ge=0, le=60)
    min_topup_idr: int = Field(default=20000, ge=20000, le=10_000_000)


class BillingTopupCreatePayload(BaseModel):
    amount_idr: int = Field(ge=20000, le=50_000_000)


class BillingBalanceAdjustPayload(BaseModel):
    delta_idr: int = Field(ge=-100_000_000, le=100_000_000)
    note: str = Field(default="", max_length=200)


class BillingQrisImageUploadPayload(BaseModel):
    data_url: str = Field(min_length=20, max_length=3_200_000)


class BillingPlanPayload(BaseModel):
    name: str = Field(min_length=2, max_length=64)
    tabs: int = Field(ge=1, le=50000)
    duration_days: int = Field(ge=1, le=3650)
    price_idr: int = Field(ge=1000, le=500_000_000)
    promo_price_idr: int = Field(default=0, ge=0, le=500_000_000)
    badge: str = Field(default="", max_length=24)
    description: str = Field(default="", max_length=240)
    sort_order: int = Field(default=10, ge=0, le=9999)
    enabled: bool = True


class BillingOrderCreatePayload(BaseModel):
    plan_id: int | None = None
    custom_tabs: int | None = Field(default=None, ge=1, le=50000)
    custom_days: int | None = Field(default=None, ge=1, le=365)
    apply_mode: str = Field(default="auto", max_length=16)


class BillingOrderConfirmPayload(BaseModel):
    payer_name: str = Field(default="", max_length=80)
    payer_note: str = Field(default="", max_length=240)


class BillingAdminDecisionPayload(BaseModel):
    note: str = Field(default="", max_length=240)
    allow_expired: bool = False


class BillingMutasiWebhookPayload(BaseModel):
    token: str = Field(default="", max_length=160)
    amount: int | float | str | None = None
    text: str = Field(default="", max_length=1200)
    title: str = Field(default="", max_length=200)
    app_name: str = Field(default="", max_length=80)
    direction: str = Field(default="", max_length=16)
    external_ref: str = Field(default="", max_length=120)
