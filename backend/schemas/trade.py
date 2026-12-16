"""Auto-Trade Hub sweep schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field

from trade_hub import DEFAULT_TRADE_FILTERS


class TradeSweepStartPayload(BaseModel):
    receiver_account_id: int | None = None
    receiver_account_ids: list[int] | None = Field(default=None, max_length=50)
    external_bankers: list[str] | None = Field(default=None, max_length=50)
    vault_id: int | None = None
    sender_account_ids: list[int] | None = None
    place_id: int = Field(default=127888232241302, ge=1)
    farm_profile_id: int | None = None
    filters: dict[str, bool] = Field(default_factory=lambda: dict(DEFAULT_TRADE_FILTERS))
    batch_size: int = Field(default=3, ge=1, le=10)
    manual_job_id: str = Field(default="", max_length=4096)
    resume_farming: bool = True
    receiver_script_id: int | None = None
    sender_script_id: int | None = None
