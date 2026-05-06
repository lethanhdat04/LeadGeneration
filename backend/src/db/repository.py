"""Data-access layer.

All SQL lives here so service modules stay focused on business logic. Each
function takes a ``Database`` plus already-validated Pydantic input and
returns hydrated Pydantic output (or a primitive when that's the natural fit).
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from src.db.client import Database
from src.models.campaign import Campaign, CampaignStats, CampaignStatus, ICPDefinition
from src.models.lead import EmailDraft, EnrichedLead, Lead, LeadStatus, RawLead


# ---------------------------------------------------------------------------
# Campaigns
# ---------------------------------------------------------------------------
async def create_campaign(
    db: Database,
    *,
    name: str,
    icp: ICPDefinition,
    lead_count: int,
    correlation_id: str,
) -> Campaign:
    record = await db.fetchrow(
        """
        INSERT INTO campaigns (name, icp, lead_count, status, correlation_id)
        VALUES ($1, $2::jsonb, $3, $4, $5)
        RETURNING *
        """,
        name,
        icp.model_dump_json(),
        lead_count,
        CampaignStatus.PENDING.value,
        correlation_id,
    )
    assert record
    return Campaign.from_record(record)


async def update_campaign_status(
    db: Database,
    campaign_id: UUID,
    status: CampaignStatus,
    *,
    error: str | None = None,
) -> None:
    await db.execute(
        """
        UPDATE campaigns
           SET status = $2, error = $3, updated_at = now()
         WHERE id = $1
        """,
        campaign_id,
        status.value,
        error,
    )


async def update_campaign_stats(
    db: Database, campaign_id: UUID, stats: CampaignStats
) -> None:
    await db.execute(
        """
        UPDATE campaigns
           SET stats = $2::jsonb, updated_at = now()
         WHERE id = $1
        """,
        campaign_id,
        stats.model_dump_json(),
    )


async def get_campaign(db: Database, campaign_id: UUID) -> Campaign | None:
    record = await db.fetchrow("SELECT * FROM campaigns WHERE id = $1", campaign_id)
    return Campaign.from_record(record) if record else None


async def list_campaigns(db: Database, *, limit: int = 50) -> list[Campaign]:
    records = await db.fetch(
        "SELECT * FROM campaigns ORDER BY created_at DESC LIMIT $1", limit
    )
    return [Campaign.from_record(r) for r in records]


# ---------------------------------------------------------------------------
# Raw leads
# ---------------------------------------------------------------------------
async def insert_raw_leads(
    db: Database, leads: list[RawLead]
) -> list[RawLead]:
    if not leads:
        return []
    out: list[RawLead] = []
    async with db.acquire() as conn:
        async with conn.transaction():
            for lead in leads:
                row = await conn.fetchrow(
                    """
                    INSERT INTO raw_leads
                        (campaign_id, source, full_name, title, company,
                         linkedin_url, location, payload)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8::jsonb)
                    RETURNING *
                    """,
                    lead.campaign_id,
                    lead.source,
                    lead.full_name,
                    lead.title,
                    lead.company,
                    lead.linkedin_url,
                    lead.location,
                    json.dumps(lead.payload),
                )
                assert row
                out.append(
                    RawLead(
                        id=row["id"],
                        campaign_id=row["campaign_id"],
                        source=row["source"],
                        full_name=row["full_name"],
                        title=row["title"],
                        company=row["company"],
                        linkedin_url=row["linkedin_url"],
                        location=row["location"],
                        payload=lead.payload,
                        created_at=row["created_at"],
                    )
                )
    return out


async def list_raw_leads(db: Database, campaign_id: UUID) -> list[RawLead]:
    records = await db.fetch(
        "SELECT * FROM raw_leads WHERE campaign_id = $1 ORDER BY created_at",
        campaign_id,
    )
    return [
        RawLead(
            id=r["id"],
            campaign_id=r["campaign_id"],
            source=r["source"],
            full_name=r["full_name"],
            title=r["title"],
            company=r["company"],
            linkedin_url=r["linkedin_url"],
            location=r["location"],
            payload=r.get("payload") or {},
            created_at=r["created_at"],
        )
        for r in records
    ]


# ---------------------------------------------------------------------------
# Enriched leads
# ---------------------------------------------------------------------------
async def insert_enriched_lead(
    db: Database, enriched: EnrichedLead
) -> EnrichedLead:
    record = await db.fetchrow(
        """
        INSERT INTO enriched_leads
            (raw_lead_id, campaign_id, email, phone, company_size,
             company_domain, industry, funding_stage, funding_amount,
             tech_stack, raw_apollo)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10::jsonb, $11::jsonb)
        ON CONFLICT (raw_lead_id) DO UPDATE
           SET email = EXCLUDED.email,
               phone = EXCLUDED.phone,
               company_size = EXCLUDED.company_size,
               company_domain = EXCLUDED.company_domain,
               industry = EXCLUDED.industry,
               funding_stage = EXCLUDED.funding_stage,
               funding_amount = EXCLUDED.funding_amount,
               tech_stack = EXCLUDED.tech_stack,
               raw_apollo = EXCLUDED.raw_apollo
        RETURNING *
        """,
        enriched.raw_lead_id,
        enriched.campaign_id,
        enriched.email,
        enriched.phone,
        enriched.company_size,
        enriched.company_domain,
        enriched.industry,
        enriched.funding_stage,
        enriched.funding_amount,
        json.dumps(enriched.tech_stack),
        json.dumps(enriched.raw_apollo) if enriched.raw_apollo else None,
    )
    assert record
    return EnrichedLead(
        id=record["id"],
        raw_lead_id=record["raw_lead_id"],
        campaign_id=record["campaign_id"],
        email=record["email"],
        phone=record["phone"],
        company_size=record["company_size"],
        company_domain=record["company_domain"],
        industry=record["industry"],
        funding_stage=record["funding_stage"],
        funding_amount=record["funding_amount"],
        tech_stack=enriched.tech_stack,
        raw_apollo=enriched.raw_apollo,
        created_at=record["created_at"],
    )


# ---------------------------------------------------------------------------
# Leads (canonical CRM rows)
# ---------------------------------------------------------------------------
async def upsert_lead(
    db: Database,
    *,
    campaign_id: UUID,
    raw: RawLead,
    enriched: EnrichedLead | None,
    score: int | None = None,
    reasoning: str | None = None,
    hooks: list[str] | None = None,
    recommended_angle: str | None = None,
    email_drafts: list[EmailDraft] | None = None,
    status: LeadStatus = LeadStatus.NEW,
) -> Lead:
    record = await db.fetchrow(
        """
        INSERT INTO leads
            (campaign_id, raw_lead_id, enriched_lead_id, full_name, title,
             company, email, phone, linkedin_url, location, industry,
             company_size, funding_stage, score, reasoning, hooks,
             recommended_angle, email_drafts, status)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13,
                $14, $15, $16::jsonb, $17, $18::jsonb, $19)
        RETURNING *
        """,
        campaign_id,
        raw.id,
        enriched.id if enriched else None,
        raw.full_name,
        raw.title,
        raw.company,
        enriched.email if enriched else None,
        enriched.phone if enriched else None,
        raw.linkedin_url,
        raw.location,
        enriched.industry if enriched else None,
        enriched.company_size if enriched else None,
        enriched.funding_stage if enriched else None,
        score,
        reasoning,
        json.dumps(hooks or []),
        recommended_angle,
        json.dumps([d.model_dump() for d in (email_drafts or [])]),
        status.value,
    )
    assert record
    return Lead.from_record(record)


async def update_lead_drafts(
    db: Database,
    lead_id: UUID,
    drafts: list[EmailDraft],
    *,
    status: LeadStatus = LeadStatus.READY_FOR_REVIEW,
) -> None:
    await db.execute(
        """
        UPDATE leads
           SET email_drafts = $2::jsonb, status = $3, updated_at = now()
         WHERE id = $1
        """,
        lead_id,
        json.dumps([d.model_dump() for d in drafts]),
        status.value,
    )


async def update_lead_status(
    db: Database, lead_id: UUID, status: LeadStatus
) -> None:
    await db.execute(
        "UPDATE leads SET status = $2, updated_at = now() WHERE id = $1",
        lead_id,
        status.value,
    )


async def list_leads(
    db: Database,
    *,
    campaign_id: UUID | None = None,
    min_score: int | None = None,
    max_score: int | None = None,
    status: LeadStatus | None = None,
    limit: int = 200,
) -> list[Lead]:
    clauses: list[str] = []
    params: list[Any] = []
    if campaign_id is not None:
        params.append(campaign_id)
        clauses.append(f"campaign_id = ${len(params)}")
    if min_score is not None:
        params.append(min_score)
        clauses.append(f"COALESCE(score, 0) >= ${len(params)}")
    if max_score is not None:
        params.append(max_score)
        clauses.append(f"COALESCE(score, 0) <= ${len(params)}")
    if status is not None:
        params.append(status.value)
        clauses.append(f"status = ${len(params)}")
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    sql = f"""
        SELECT * FROM leads
        {where}
        ORDER BY COALESCE(score, 0) DESC, created_at DESC
        LIMIT ${len(params)}
    """
    records = await db.fetch(sql, *params)
    return [Lead.from_record(r) for r in records]


async def get_lead(db: Database, lead_id: UUID) -> Lead | None:
    record = await db.fetchrow("SELECT * FROM leads WHERE id = $1", lead_id)
    return Lead.from_record(record) if record else None


# ---------------------------------------------------------------------------
# Usage
# ---------------------------------------------------------------------------
async def insert_usage(
    db: Database,
    *,
    campaign_id: UUID | None,
    stage: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cost_usd: float,
) -> None:
    await db.execute(
        """
        INSERT INTO usage_events
            (campaign_id, stage, model, input_tokens, output_tokens, cost_usd)
        VALUES ($1, $2, $3, $4, $5, $6)
        """,
        campaign_id,
        stage,
        model,
        input_tokens,
        output_tokens,
        cost_usd,
    )


async def usage_summary(db: Database, campaign_id: UUID | None = None) -> dict[str, Any]:
    if campaign_id is not None:
        rows = await db.fetch(
            """
            SELECT stage,
                   COUNT(*)            AS events,
                   SUM(input_tokens)   AS input_tokens,
                   SUM(output_tokens)  AS output_tokens,
                   SUM(cost_usd)       AS cost_usd
              FROM usage_events
             WHERE campaign_id = $1
             GROUP BY stage
            """,
            campaign_id,
        )
    else:
        rows = await db.fetch(
            """
            SELECT stage,
                   COUNT(*)            AS events,
                   SUM(input_tokens)   AS input_tokens,
                   SUM(output_tokens)  AS output_tokens,
                   SUM(cost_usd)       AS cost_usd
              FROM usage_events
             GROUP BY stage
            """
        )

    by_stage: dict[str, dict[str, float | int]] = {}
    total_events = 0
    total_in = 0
    total_out = 0
    total_cost = 0.0
    for row in rows:
        by_stage[row["stage"]] = {
            "events": int(row["events"] or 0),
            "input_tokens": int(row["input_tokens"] or 0),
            "output_tokens": int(row["output_tokens"] or 0),
            "cost_usd": float(row["cost_usd"] or 0.0),
        }
        total_events += int(row["events"] or 0)
        total_in += int(row["input_tokens"] or 0)
        total_out += int(row["output_tokens"] or 0)
        total_cost += float(row["cost_usd"] or 0.0)

    return {
        "total_events": total_events,
        "total_input_tokens": total_in,
        "total_output_tokens": total_out,
        "total_cost_usd": round(total_cost, 6),
        "by_stage": by_stage,
    }
