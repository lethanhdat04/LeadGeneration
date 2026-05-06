"""Enricher service tests."""

from __future__ import annotations

from uuid import uuid4

from src.models.lead import RawLead
from src.services.enricher import EnricherService


def _raw() -> RawLead:
    return RawLead(
        campaign_id=uuid4(),
        full_name="Jane Doe",
        title="CTO",
        company="Acme Inc",
        location="SF",
        payload={"company_domain": "acme.com", "industry": "SaaS"},
    )


async def test_demo_enrichment_is_deterministic() -> None:
    raw = _raw()
    a = await EnricherService().enrich(raw)
    b = await EnricherService().enrich(raw)
    assert a.email == b.email
    assert a.tech_stack == b.tech_stack


async def test_demo_enrichment_fields_present() -> None:
    enriched = await EnricherService().enrich(_raw())
    assert enriched.email and "@" in enriched.email
    assert enriched.phone
    assert enriched.company_size
    assert enriched.tech_stack
    assert enriched.industry == "SaaS"
