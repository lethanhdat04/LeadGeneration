"""Lead-shaped models: raw -> enriched -> qualified -> drafted."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Stage A: Raw scrape output
# ---------------------------------------------------------------------------
class RawLead(BaseModel):
    """A lead as scraped — minimal structure, full payload preserved."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID | None = None
    campaign_id: UUID
    source: str = "apify_linkedin"
    full_name: str
    title: str | None = None
    company: str
    linkedin_url: str | None = None
    location: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime | None = None


# ---------------------------------------------------------------------------
# Stage B: Apollo enrichment output
# ---------------------------------------------------------------------------
class EnrichedLead(BaseModel):
    """Lead post-Apollo enrichment."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID | None = None
    raw_lead_id: UUID | None = None  # may be None until the raw lead is persisted
    campaign_id: UUID
    email: str | None = None  # not EmailStr — Apollo occasionally returns guessed emails
    phone: str | None = None
    company_size: str | None = None
    company_domain: str | None = None
    industry: str | None = None
    funding_stage: str | None = None
    funding_amount: str | None = None
    tech_stack: list[str] = Field(default_factory=list)
    raw_apollo: dict[str, Any] | None = None
    created_at: datetime | None = None


# ---------------------------------------------------------------------------
# Stage C: Qualification (Claude structured output)
# ---------------------------------------------------------------------------
RecommendedAngle = Literal["pain_point", "social_proof", "curiosity", "value_prop"]


class QualificationResult(BaseModel):
    """Structured output we ask Claude to emit when scoring a lead.

    Mirrors the schema in the project brief verbatim — kept loose enough
    that Claude can satisfy it with tool-use or strict JSON output without
    hand-holding.
    """

    score: int = Field(..., ge=1, le=10, description="Overall ICP fit, 1 (worst) to 10 (best).")
    reasoning: str = Field(..., min_length=10, max_length=600)
    hooks: list[str] = Field(
        ...,
        min_length=1,
        max_length=5,
        description="Concrete personalization hooks — facts the rep can quote.",
    )
    recommended_angle: RecommendedAngle = "value_prop"

    @field_validator("hooks")
    @classmethod
    def _strip_hooks(cls, value: list[str]) -> list[str]:
        return [h.strip() for h in value if h and h.strip()]


# ---------------------------------------------------------------------------
# Stage D: Email drafts
# ---------------------------------------------------------------------------
class EmailDraft(BaseModel):
    """One of three personalized variants per qualified lead."""

    variant: int = Field(..., ge=1, le=10)
    angle: RecommendedAngle
    subject: str = Field(..., min_length=1, max_length=140)
    body: str = Field(..., min_length=1, max_length=2000)
    word_count: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _ensure_word_count(self) -> EmailDraft:
        if not self.word_count:
            object.__setattr__(self, "word_count", len(self.body.split()))
        return self


# ---------------------------------------------------------------------------
# Final CRM-shaped record
# ---------------------------------------------------------------------------
class LeadStatus(str, Enum):
    NEW = "new"
    QUALIFIED = "qualified"
    REJECTED = "rejected"
    READY_FOR_REVIEW = "ready_for_review"
    APPROVED = "approved"
    SENT = "sent"


class Lead(BaseModel):
    """The canonical CRM-shaped lead row stored in the ``leads`` table."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID | None = None
    campaign_id: UUID
    raw_lead_id: UUID | None = None
    enriched_lead_id: UUID | None = None
    full_name: str
    title: str | None = None
    company: str
    email: str | None = None
    phone: str | None = None
    linkedin_url: str | None = None
    location: str | None = None
    industry: str | None = None
    company_size: str | None = None
    funding_stage: str | None = None
    score: int | None = None
    reasoning: str | None = None
    hooks: list[str] = Field(default_factory=list)
    recommended_angle: RecommendedAngle | None = None
    email_drafts: list[EmailDraft] = Field(default_factory=list)
    status: LeadStatus = LeadStatus.NEW
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> Lead:
        """Hydrate a Lead from a raw DB record (handles JSONB columns)."""
        return cls(
            id=record["id"],
            campaign_id=record["campaign_id"],
            raw_lead_id=record.get("raw_lead_id"),
            enriched_lead_id=record.get("enriched_lead_id"),
            full_name=record["full_name"],
            title=record.get("title"),
            company=record["company"],
            email=record.get("email"),
            phone=record.get("phone"),
            linkedin_url=record.get("linkedin_url"),
            location=record.get("location"),
            industry=record.get("industry"),
            company_size=record.get("company_size"),
            funding_stage=record.get("funding_stage"),
            score=record.get("score"),
            reasoning=record.get("reasoning"),
            hooks=record.get("hooks") or [],
            recommended_angle=record.get("recommended_angle"),
            email_drafts=[EmailDraft(**d) for d in (record.get("email_drafts") or [])],
            status=LeadStatus(record.get("status", "new")),
            created_at=record.get("created_at"),
            updated_at=record.get("updated_at"),
        )
