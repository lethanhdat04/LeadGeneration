"""Scraper service tests — exercise the demo path end-to-end."""

from __future__ import annotations

from uuid import uuid4

import pytest

from src.models.campaign import ICPDefinition
from src.services.scraper import ScraperService


@pytest.fixture
def icp() -> ICPDefinition:
    return ICPDefinition(
        target_roles=["CTO", "VP Engineering"],
        company_size="10-50",
        industries=["SaaS"],
        geography=["United States"],
        signals=["raised Series A"],
    )


async def test_demo_scrape_produces_requested_count(icp: ICPDefinition) -> None:
    cid = uuid4()
    service = ScraperService()
    leads = await service.scrape(cid, icp, lead_count=12)
    assert len(leads) == 12
    assert all(lead.campaign_id == cid for lead in leads)
    assert all(lead.full_name and lead.company for lead in leads)


async def test_demo_scrape_is_deterministic(icp: ICPDefinition) -> None:
    """Same campaign id -> same leads. Important for replayable demos."""
    cid = uuid4()
    a = await ScraperService().scrape(cid, icp, lead_count=5)
    b = await ScraperService().scrape(cid, icp, lead_count=5)
    assert [lead.full_name for lead in a] == [lead.full_name for lead in b]


async def test_titles_biased_toward_icp(icp: ICPDefinition) -> None:
    leads = await ScraperService().scrape(uuid4(), icp, lead_count=20)
    # Substring match — fixture titles like "Co-founder & CTO" should still
    # count as a CTO match.
    matching = [
        lead
        for lead in leads
        if lead.title
        and any(t.lower() in lead.title.lower() for t in icp.target_roles)
    ]
    assert len(matching) >= 10
