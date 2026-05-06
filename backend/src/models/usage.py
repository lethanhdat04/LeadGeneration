"""Token usage telemetry."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UsageEvent(BaseModel):
    """A single Claude call's token + cost record."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID | None = None
    campaign_id: UUID | None = None
    stage: Literal["qualify", "email_draft"]
    model: str
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0)
    created_at: datetime | None = None


class UsageSummary(BaseModel):
    """Aggregated usage returned by ``GET /api/usage``."""

    total_events: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_cost_usd: float = 0.0
    by_stage: dict[str, dict[str, float | int]] = Field(default_factory=dict)
