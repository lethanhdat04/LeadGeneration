"""Shared test fixtures.

The test suite never touches a real database or external API. Every
external dependency has an in-memory drop-in:

- ``InMemoryRepo`` patches every ``src.db.repository`` function so the
  pipeline can run end-to-end against Python dicts.
- ``mock_anthropic_client`` overrides the AsyncAnthropic singleton with a
  stub that returns canned tool-use responses.
- ``demo_settings`` flips ``DEMO_MODE=true`` so service mock branches run.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest

# Ensure ``src`` is importable. The pyproject.toml puts the package under
# ``backend/src``, but running pytest from ``backend/`` means we need this
# fallback so test imports don't depend on a packaged install.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def _isolate_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Clear cached settings + force demo mode for every test by default."""
    from src.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-TEST")
    monkeypatch.setenv("APIFY_API_TOKEN", "apify_TEST")
    monkeypatch.setenv("APOLLO_API_KEY", "TEST")
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "")
    monkeypatch.setenv("LOG_LEVEL", "WARNING")


# ---------------------------------------------------------------------------
# In-memory repository
# ---------------------------------------------------------------------------
class InMemoryStore:
    """Tiny in-memory replacement for the Postgres-backed repository.

    Mirrors only the fields and behaviors the pipeline actually relies on.
    Each method is async to match the real signatures.
    """

    def __init__(self) -> None:
        self.campaigns: dict[UUID, dict[str, Any]] = {}
        self.raw_leads: dict[UUID, dict[str, Any]] = {}
        self.enriched_leads: dict[UUID, dict[str, Any]] = {}
        self.leads: dict[UUID, dict[str, Any]] = {}
        self.usage: list[dict[str, Any]] = []


@pytest.fixture
def store() -> InMemoryStore:
    return InMemoryStore()


@pytest.fixture
def patched_repo(monkeypatch: pytest.MonkeyPatch, store: InMemoryStore):
    """Monkeypatch every repository function to use ``store``."""
    from datetime import datetime, timezone

    from src.db import repository
    from src.models.campaign import Campaign, CampaignStats, CampaignStatus
    from src.models.lead import EmailDraft, EnrichedLead, Lead, LeadStatus, RawLead

    async def create_campaign(db, *, name, icp, lead_count, correlation_id):
        cid = uuid4()
        now = datetime.now(timezone.utc)
        record = {
            "id": cid,
            "name": name,
            "icp": icp.model_dump(),
            "lead_count": lead_count,
            "status": CampaignStatus.PENDING.value,
            "correlation_id": correlation_id,
            "error": None,
            "stats": CampaignStats().model_dump(),
            "created_at": now,
            "updated_at": now,
        }
        store.campaigns[cid] = record
        return Campaign.from_record(record)

    async def update_campaign_status(db, campaign_id, status, *, error=None):
        rec = store.campaigns[campaign_id]
        rec["status"] = status.value
        rec["error"] = error

    async def update_campaign_stats(db, campaign_id, stats):
        store.campaigns[campaign_id]["stats"] = stats.model_dump()

    async def get_campaign(db, campaign_id):
        rec = store.campaigns.get(campaign_id)
        return Campaign.from_record(rec) if rec else None

    async def list_campaigns(db, *, limit=50):
        return [Campaign.from_record(r) for r in list(store.campaigns.values())[:limit]]

    async def insert_raw_leads(db, leads):
        out = []
        for lead in leads:
            new_id = uuid4()
            record = lead.model_dump()
            record["id"] = new_id
            record["created_at"] = datetime.now(timezone.utc)
            store.raw_leads[new_id] = record
            out.append(RawLead(**record))
        return out

    async def insert_enriched_lead(db, enriched):
        new_id = enriched.id or uuid4()
        record = enriched.model_dump()
        record["id"] = new_id
        record["created_at"] = datetime.now(timezone.utc)
        store.enriched_leads[new_id] = record
        return EnrichedLead(**record)

    async def upsert_lead(
        db,
        *,
        campaign_id,
        raw,
        enriched,
        score=None,
        reasoning=None,
        hooks=None,
        recommended_angle=None,
        email_drafts=None,
        status=LeadStatus.NEW,
    ):
        new_id = uuid4()
        rec = {
            "id": new_id,
            "campaign_id": campaign_id,
            "raw_lead_id": raw.id,
            "enriched_lead_id": enriched.id if enriched else None,
            "full_name": raw.full_name,
            "title": raw.title,
            "company": raw.company,
            "email": enriched.email if enriched else None,
            "phone": enriched.phone if enriched else None,
            "linkedin_url": raw.linkedin_url,
            "location": raw.location,
            "industry": enriched.industry if enriched else None,
            "company_size": enriched.company_size if enriched else None,
            "funding_stage": enriched.funding_stage if enriched else None,
            "score": score,
            "reasoning": reasoning,
            "hooks": hooks or [],
            "recommended_angle": recommended_angle,
            "email_drafts": [d.model_dump() for d in (email_drafts or [])],
            "status": status.value,
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        }
        store.leads[new_id] = rec
        return Lead.from_record(rec)

    async def update_lead_drafts(db, lead_id, drafts, *, status=LeadStatus.READY_FOR_REVIEW):
        rec = store.leads[lead_id]
        rec["email_drafts"] = [d.model_dump() for d in drafts]
        rec["status"] = status.value

    async def update_lead_status(db, lead_id, status):
        store.leads[lead_id]["status"] = status.value

    async def list_leads(db, *, campaign_id=None, min_score=None, max_score=None, status=None, limit=200):
        rows = list(store.leads.values())
        if campaign_id:
            rows = [r for r in rows if r["campaign_id"] == campaign_id]
        if min_score is not None:
            rows = [r for r in rows if (r.get("score") or 0) >= min_score]
        if max_score is not None:
            rows = [r for r in rows if (r.get("score") or 0) <= max_score]
        if status is not None:
            rows = [r for r in rows if r["status"] == status.value]
        rows.sort(key=lambda r: (-(r.get("score") or 0), r["created_at"]))
        return [Lead.from_record(r) for r in rows[:limit]]

    async def get_lead(db, lead_id):
        rec = store.leads.get(lead_id)
        return Lead.from_record(rec) if rec else None

    async def insert_usage(db, *, campaign_id, stage, model, input_tokens, output_tokens, cost_usd):
        store.usage.append(
            {
                "campaign_id": campaign_id,
                "stage": stage,
                "model": model,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cost_usd": cost_usd,
            }
        )

    async def usage_summary(db, campaign_id=None):
        events = store.usage
        if campaign_id:
            events = [e for e in events if e["campaign_id"] == campaign_id]
        by_stage: dict[str, dict[str, float | int]] = {}
        total_in = total_out = 0
        total_cost = 0.0
        for e in events:
            s = by_stage.setdefault(
                e["stage"],
                {"events": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0},
            )
            s["events"] = int(s["events"]) + 1
            s["input_tokens"] = int(s["input_tokens"]) + e["input_tokens"]
            s["output_tokens"] = int(s["output_tokens"]) + e["output_tokens"]
            s["cost_usd"] = float(s["cost_usd"]) + e["cost_usd"]
            total_in += e["input_tokens"]
            total_out += e["output_tokens"]
            total_cost += e["cost_usd"]
        return {
            "total_events": len(events),
            "total_input_tokens": total_in,
            "total_output_tokens": total_out,
            "total_cost_usd": round(total_cost, 6),
            "by_stage": by_stage,
        }

    monkeypatch.setattr(repository, "create_campaign", create_campaign)
    monkeypatch.setattr(repository, "update_campaign_status", update_campaign_status)
    monkeypatch.setattr(repository, "update_campaign_stats", update_campaign_stats)
    monkeypatch.setattr(repository, "get_campaign", get_campaign)
    monkeypatch.setattr(repository, "list_campaigns", list_campaigns)
    monkeypatch.setattr(repository, "insert_raw_leads", insert_raw_leads)
    monkeypatch.setattr(repository, "insert_enriched_lead", insert_enriched_lead)
    monkeypatch.setattr(repository, "upsert_lead", upsert_lead)
    monkeypatch.setattr(repository, "update_lead_drafts", update_lead_drafts)
    monkeypatch.setattr(repository, "update_lead_status", update_lead_status)
    monkeypatch.setattr(repository, "list_leads", list_leads)
    monkeypatch.setattr(repository, "get_lead", get_lead)
    monkeypatch.setattr(repository, "insert_usage", insert_usage)
    monkeypatch.setattr(repository, "usage_summary", usage_summary)
    return store


@pytest.fixture
def fake_db():
    """A placeholder DB object — the in-memory repo never reads from it."""

    class _Stub:
        async def connect(self) -> None: ...
        async def disconnect(self) -> None: ...
        async def run_migrations(self) -> list[str]:
            return []
        async def fetch(self, *_a, **_k) -> list:  # pragma: no cover
            return []
        async def fetchrow(self, *_a, **_k):  # pragma: no cover
            return None
        async def execute(self, *_a, **_k) -> str:  # pragma: no cover
            return ""

    return _Stub()
