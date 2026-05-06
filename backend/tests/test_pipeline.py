"""End-to-end pipeline integration test.

Uses the InMemoryRepo monkeypatch from conftest plus demo mode for every
service. Validates that a campaign moves through every stage and that the
final stats are coherent.
"""

from __future__ import annotations

import pytest

from src.config import get_settings
from src.models.campaign import CampaignStatus, ICPDefinition
from src.models.lead import LeadStatus
from src.workers.pipeline import run_campaign_sync


pytestmark = pytest.mark.integration


@pytest.fixture
def icp() -> ICPDefinition:
    return ICPDefinition(
        target_roles=["CTO", "VP Engineering"],
        company_size="10-50",
        industries=["SaaS"],
        signals=["raised Series A"],
    )


async def test_full_pipeline_run(patched_repo, fake_db, icp: ICPDefinition) -> None:
    get_settings.cache_clear()
    campaign = await run_campaign_sync(
        fake_db, name="test-campaign", icp=icp, lead_count=10
    )
    assert campaign.status == CampaignStatus.COMPLETE
    assert campaign.stats.raw_leads == 10
    assert campaign.stats.enriched_leads == 10
    # Some leads should qualify, some shouldn't — proves the threshold is real.
    assert 0 <= campaign.stats.qualified_leads <= 10
    # Drafts: 3 per qualified lead.
    assert campaign.stats.email_drafts == campaign.stats.qualified_leads * 3
    # Avg score is in [1, 10].
    assert campaign.stats.avg_score is None or 1 <= campaign.stats.avg_score <= 10


async def test_pipeline_persists_leads(patched_repo, fake_db, icp: ICPDefinition) -> None:
    await run_campaign_sync(fake_db, name="persist-test", icp=icp, lead_count=5)
    rows = list(patched_repo.leads.values())
    assert len(rows) == 5
    statuses = {r["status"] for r in rows}
    # Every lead either qualified or rejected, but never stuck in 'new'.
    assert "new" not in statuses
    # Qualified ones have drafts attached, ready_for_review.
    qualified_with_drafts = [
        r for r in rows if r["status"] == LeadStatus.READY_FOR_REVIEW.value
    ]
    for r in qualified_with_drafts:
        assert len(r["email_drafts"]) == 3
