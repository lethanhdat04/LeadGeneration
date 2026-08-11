"""Campaign + ICP models."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CampaignStatus(StrEnum):
    """Lifecycle states for a campaign run."""

    PENDING = "pending"
    SCRAPING = "scraping"
    ENRICHING = "enriching"
    QUALIFYING = "qualifying"
    DRAFTING = "drafting"
    COMPLETE = "complete"
    FAILED = "failed"


class ICPDefinition(BaseModel):
    """The ideal-customer-profile filter the user submits with a campaign."""

    target_roles: list[str] = Field(
        ...,
        min_length=1,
        examples=[["CTO", "VP Engineering"]],
        description="Job titles to search for.",
    )
    company_size: str = Field(
        ...,
        examples=["10-50"],
        description="Headcount band, free-form so we can pass it straight to scrapers.",
    )
    industries: list[str] = Field(
        ..., min_length=1, examples=[["SaaS", "DevTools"]]
    )
    geography: list[str] = Field(
        default_factory=lambda: ["United States"], examples=[["United States"]]
    )
    signals: list[str] = Field(
        default_factory=list,
        examples=[["recently raised Series A", "hiring engineers"]],
        description="Buying signals to bias scraping + qualification.",
    )


class CampaignCreate(BaseModel):
    """Request body for ``POST /api/campaigns``."""

    name: str = Field(..., min_length=1, max_length=200)
    target_roles: list[str] = Field(..., min_length=1)
    company_size: str
    industries: list[str] = Field(..., min_length=1)
    geography: list[str] = Field(default_factory=lambda: ["United States"])
    signals: list[str] = Field(default_factory=list)
    lead_count: int = Field(default=50, ge=1, le=500)

    @field_validator("name", "company_size")
    @classmethod
    def _strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("must not be blank")
        return cleaned

    @field_validator("target_roles", "industries", "geography", "signals")
    @classmethod
    def _clean_list_values(cls, values: list[str]) -> list[str]:
        """Trim and de-duplicate comma-separated form values."""
        return list(dict.fromkeys(value.strip() for value in values if value.strip()))

    @field_validator("target_roles", "industries", "geography")
    @classmethod
    def _require_list_values(cls, values: list[str]) -> list[str]:
        if not values:
            raise ValueError("must contain at least one non-blank value")
        return values

    def to_icp(self) -> ICPDefinition:
        return ICPDefinition(
            target_roles=self.target_roles,
            company_size=self.company_size,
            industries=self.industries,
            geography=self.geography,
            signals=self.signals,
        )


class CampaignStats(BaseModel):
    """Per-campaign telemetry surfaced to the dashboard."""

    raw_leads: int = 0
    enriched_leads: int = 0
    qualified_leads: int = 0
    email_drafts: int = 0
    avg_score: float | None = None
    total_tokens: int = 0
    total_cost_usd: float = 0.0


class Campaign(BaseModel):
    """A row from the ``campaigns`` table."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    icp: ICPDefinition
    lead_count: int
    status: CampaignStatus
    correlation_id: str
    error: str | None = None
    stats: CampaignStats = Field(default_factory=CampaignStats)
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> Campaign:
        """Hydrate a Campaign from a raw DB record (handles JSONB columns)."""
        icp_data = record["icp"] if isinstance(record["icp"], dict) else {}
        stats_data = record.get("stats") or {}
        return cls(
            id=record["id"],
            name=record["name"],
            icp=ICPDefinition(**icp_data),
            lead_count=record["lead_count"],
            status=CampaignStatus(record["status"]),
            correlation_id=record["correlation_id"],
            error=record.get("error"),
            stats=CampaignStats(**stats_data) if stats_data else CampaignStats(),
            created_at=record["created_at"],
            updated_at=record["updated_at"],
        )
