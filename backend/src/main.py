"""FastAPI application — the public HTTP surface.

Endpoints:
  GET  /                  Health/info
  GET  /healthz           Liveness probe
  POST /api/campaigns     Kick off a new campaign
  GET  /api/campaigns     List recent campaigns
  GET  /api/campaigns/{id}        Inspect one campaign
  GET  /api/campaigns/{id}/leads  Leads for a campaign
  GET  /api/leads                 Global lead list with filters
  GET  /api/leads/{id}            One lead with full enrichment + drafts
  POST /api/leads/{id}/approve    Mark approved (CRM transition)
  POST /api/leads/{id}/sent       Mark sent
  GET  /api/usage                 Token + cost summary
"""

from __future__ import annotations

import csv
import io
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from src import __version__
from src.config import Settings, get_settings
from src.db import repository
from src.db.client import Database, get_db
from src.models.campaign import Campaign, CampaignCreate
from src.models.lead import EmailDraft, Lead, LeadStatus
from src.utils.logging import configure_logging, get_logger
from src.workers.pipeline import launch_campaign, shutdown_campaign_tasks

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    db = get_db()
    try:
        await db.connect()
        # Best-effort migration on boot. Idempotent (CREATE IF NOT EXISTS).
        try:
            await db.run_migrations()
        except Exception as exc:  # pragma: no cover — logging only
            log.warning("startup.migrations_failed", error=str(exc))
        yield
    finally:
        await shutdown_campaign_tasks()
        await db.disconnect()


app = FastAPI(
    title="Lead Pipeline API",
    description="AI-driven lead scraping, enrichment, qualification, and outreach.",
    version=__version__,
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------
class Info(BaseModel):
    name: str
    version: str
    demo_mode: bool


@app.get("/", response_model=Info, tags=["meta"])
async def root(settings: Settings = Depends(get_settings)) -> Info:
    return Info(name="lead-pipeline", version=__version__, demo_mode=settings.is_demo)


@app.get("/healthz", tags=["meta"])
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Campaigns
# ---------------------------------------------------------------------------
@app.post("/api/campaigns", response_model=Campaign, status_code=202, tags=["campaigns"])
async def create_campaign(
    payload: CampaignCreate,
    settings: Settings = Depends(get_settings),
    db: Database = Depends(get_db),
) -> Campaign:
    """Kick off a new campaign. Returns immediately with status=pending; the
    pipeline runs as a background task."""
    campaign = await launch_campaign(
        db,
        name=payload.name,
        icp=payload.to_icp(),
        lead_count=payload.lead_count,
        settings=settings,
    )
    return campaign


@app.get("/api/campaigns", response_model=list[Campaign], tags=["campaigns"])
async def list_campaigns(
    limit: int = Query(50, ge=1, le=200),
    db: Database = Depends(get_db),
) -> list[Campaign]:
    return await repository.list_campaigns(db, limit=limit)


@app.get("/api/campaigns/{campaign_id}", response_model=Campaign, tags=["campaigns"])
async def get_campaign(
    campaign_id: UUID, db: Database = Depends(get_db)
) -> Campaign:
    campaign = await repository.get_campaign(db, campaign_id)
    if not campaign:
        raise HTTPException(status_code=404, detail="campaign not found")
    return campaign


@app.get(
    "/api/campaigns/{campaign_id}/leads",
    response_model=list[Lead],
    tags=["campaigns"],
)
async def campaign_leads(
    campaign_id: UUID,
    min_score: int | None = Query(None, ge=1, le=10),
    max_score: int | None = Query(None, ge=1, le=10),
    status: LeadStatus | None = None,
    limit: int = Query(200, ge=1, le=500),
    db: Database = Depends(get_db),
) -> list[Lead]:
    return await repository.list_leads(
        db,
        campaign_id=campaign_id,
        min_score=min_score,
        max_score=max_score,
        status=status,
        limit=limit,
    )


# ---------------------------------------------------------------------------
# Leads
# ---------------------------------------------------------------------------
@app.get("/api/leads", response_model=list[Lead], tags=["leads"])
async def list_leads(
    campaign_id: UUID | None = None,
    min_score: int | None = Query(None, ge=1, le=10),
    max_score: int | None = Query(None, ge=1, le=10),
    status: LeadStatus | None = None,
    limit: int = Query(200, ge=1, le=500),
    db: Database = Depends(get_db),
) -> list[Lead]:
    return await repository.list_leads(
        db,
        campaign_id=campaign_id,
        min_score=min_score,
        max_score=max_score,
        status=status,
        limit=limit,
    )


@app.get("/api/leads/{lead_id}", response_model=Lead, tags=["leads"])
async def get_lead(lead_id: UUID, db: Database = Depends(get_db)) -> Lead:
    lead = await repository.get_lead(db, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="lead not found")
    return lead


@app.post("/api/leads/{lead_id}/approve", response_model=Lead, tags=["leads"])
async def approve_lead(lead_id: UUID, db: Database = Depends(get_db)) -> Lead:
    current = await repository.get_lead(db, lead_id)
    if not current:
        raise HTTPException(status_code=404, detail="lead not found")
    if current.status not in {LeadStatus.READY_FOR_REVIEW, LeadStatus.APPROVED}:
        raise HTTPException(
            status_code=409,
            detail=f"lead cannot be approved from status '{current.status.value}'",
        )
    await repository.update_lead_status(db, lead_id, LeadStatus.APPROVED)
    lead = await repository.get_lead(db, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="lead not found")
    return lead


@app.post("/api/leads/{lead_id}/sent", response_model=Lead, tags=["leads"])
async def mark_sent(lead_id: UUID, db: Database = Depends(get_db)) -> Lead:
    current = await repository.get_lead(db, lead_id)
    if not current:
        raise HTTPException(status_code=404, detail="lead not found")
    if current.status not in {LeadStatus.APPROVED, LeadStatus.SENT}:
        raise HTTPException(
            status_code=409,
            detail=f"lead cannot be marked sent from status '{current.status.value}'",
        )
    await repository.update_lead_status(db, lead_id, LeadStatus.SENT)
    lead = await repository.get_lead(db, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="lead not found")
    return lead


@app.get("/api/leads.csv", tags=["leads"])
async def export_csv(
    lead_id: UUID | None = None,
    campaign_id: UUID | None = None,
    min_score: int | None = Query(None, ge=1, le=10),
    max_score: int | None = Query(None, ge=1, le=10),
    status: LeadStatus | None = None,
    db: Database = Depends(get_db),
) -> Response:
    if min_score is not None and max_score is not None and min_score > max_score:
        raise HTTPException(status_code=422, detail="min_score must not exceed max_score")

    if lead_id is not None:
        lead = await repository.get_lead(db, lead_id)
        if not lead:
            raise HTTPException(status_code=404, detail="lead not found")
        leads = [lead]
    else:
        leads = await repository.list_leads(
            db,
            campaign_id=campaign_id,
            min_score=min_score,
            max_score=max_score,
            status=status,
            limit=500,
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "full_name",
            "title",
            "company",
            "email",
            "phone",
            "linkedin_url",
            "location",
            "industry",
            "company_size",
            "funding_stage",
            "score",
            "recommended_angle",
            "status",
            "subject_v1",
            "body_v1",
            "subject_v2",
            "body_v2",
            "subject_v3",
            "body_v3",
        ]
    )
    for lead in leads:
        drafts: list[EmailDraft | None] = [*lead.email_drafts, None, None, None]
        writer.writerow(
            [
                str(lead.id),
                lead.full_name,
                lead.title or "",
                lead.company,
                lead.email or "",
                lead.phone or "",
                lead.linkedin_url or "",
                lead.location or "",
                lead.industry or "",
                lead.company_size or "",
                lead.funding_stage or "",
                lead.score if lead.score is not None else "",
                lead.recommended_angle or "",
                lead.status.value,
                drafts[0].subject if drafts[0] else "",
                drafts[0].body if drafts[0] else "",
                drafts[1].subject if drafts[1] else "",
                drafts[1].body if drafts[1] else "",
                drafts[2].subject if drafts[2] else "",
                drafts[2].body if drafts[2] else "",
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=leads.csv"},
    )


# ---------------------------------------------------------------------------
# Usage / cost
# ---------------------------------------------------------------------------
@app.get("/api/usage", tags=["usage"])
async def usage(
    campaign_id: UUID | None = None,
    db: Database = Depends(get_db),
) -> dict[str, Any]:
    return await repository.usage_summary(db, campaign_id)
