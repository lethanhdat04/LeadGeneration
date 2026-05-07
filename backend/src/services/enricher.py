"""Stage B — Enrich raw leads with Apollo.io data.

Apollo's people-enrichment endpoint takes a name + company (or LinkedIn URL)
and returns email, phone, firmographics, and tech stack. We mirror the
fields we care about into ``EnrichedLead`` and keep the full Apollo
response in ``raw_apollo`` so future feature work doesn't need a re-fetch.
"""

from __future__ import annotations

import random
from typing import Any

import httpx

from src.config import Settings, get_settings
from src.models.lead import EnrichedLead, RawLead
from src.utils.logging import get_logger
from src.utils.retry import async_retrying

log = get_logger(__name__)


_TECH_STACK_POOL = [
    "Stripe", "Segment", "Snowflake", "PostgreSQL", "Datadog", "Vercel",
    "AWS", "GCP", "Kubernetes", "Linear", "Notion", "Slack", "GitHub",
    "Anthropic", "OpenAI", "PostHog", "Sentry", "Cloudflare",
]
_FUNDING_STAGES = [
    "Pre-seed", "Seed", "Series A", "Series B", "Series C", "Bootstrapped",
]
_COMPANY_SIZES = ["1-10", "11-50", "51-200", "201-500", "501-1000"]


class EnricherService:
    """Apollo enrichment with a deterministic mock fallback."""

    def __init__(self, settings: Settings | None = None, client: httpx.AsyncClient | None = None) -> None:
        self.settings = settings or get_settings()
        self._client = client

    async def enrich(self, raw: RawLead) -> EnrichedLead:
        if self.settings.is_demo:
            return _mock_enrich(raw)

        async for attempt in async_retrying(retry_on=(httpx.HTTPError, RuntimeError)):
            with attempt:
                payload = await self._call_apollo(raw)
                return _from_apollo(raw, payload)
        # Should never reach here; AsyncRetrying re-raises on exhaustion.
        return _mock_enrich(raw)  # pragma: no cover

    async def _call_apollo(self, raw: RawLead) -> dict[str, Any]:
        """POST to Apollo's people enrichment endpoint."""
        client = self._client or httpx.AsyncClient(timeout=15.0)
        try:
            url = f"{self.settings.apollo_base_url}/people/match"
            params = {
                "name": raw.full_name,
                "organization_name": raw.company,
                "linkedin_url": raw.linkedin_url,
                "api_key": self.settings.apollo_api_key,
            }
            resp = await client.post(url, json=params)
            resp.raise_for_status()
            data: dict[str, Any] = resp.json()
            return data
        finally:
            if self._client is None:
                await client.aclose()


def _mock_enrich(raw: RawLead) -> EnrichedLead:
    """Deterministic fake enrichment seeded from the lead's name+company.

    We seed the RNG so the same lead always gets the same fake email, which
    keeps tests stable and demo runs reproducible.
    """
    rng = random.Random(f"{raw.full_name}|{raw.company}")
    domain = (raw.payload.get("company_domain") if raw.payload else None) or (
        _slugify(raw.company) + ".com"
    )
    first, _, last = raw.full_name.partition(" ")
    email_local = f"{first.lower()}.{(last or 'doe').lower()}".replace(" ", ".")
    tech = rng.sample(_TECH_STACK_POOL, k=rng.randint(3, 6))
    funding_stage = rng.choice(_FUNDING_STAGES)
    funding_amount = (
        f"${rng.choice([2, 5, 8, 12, 25, 40])}M" if "Series" in funding_stage else None
    )

    return EnrichedLead(
        raw_lead_id=raw.id,  # may be None until DB-persisted
        campaign_id=raw.campaign_id,
        email=f"{email_local}@{domain}",
        phone=f"+1-555-{rng.randint(100, 999)}-{rng.randint(1000, 9999)}",
        company_size=rng.choice(_COMPANY_SIZES),
        company_domain=domain,
        industry=raw.payload.get("industry") if raw.payload else None,
        funding_stage=funding_stage,
        funding_amount=funding_amount,
        tech_stack=tech,
        raw_apollo={"_mocked": True, "domain": domain},
    )


def _from_apollo(raw: RawLead, payload: dict[str, Any]) -> EnrichedLead:
    """Translate a real Apollo response into our ``EnrichedLead`` schema."""
    person = payload.get("person") or payload
    org = person.get("organization") or {}
    funding = org.get("funding_events") or []
    last_funding = funding[-1] if funding else {}
    return EnrichedLead(
        raw_lead_id=raw.id,
        campaign_id=raw.campaign_id,
        email=person.get("email"),
        phone=person.get("phone_numbers", [{}])[0].get("raw_number") if person.get("phone_numbers") else None,
        company_size=org.get("estimated_num_employees_band") or org.get("size"),
        company_domain=org.get("primary_domain"),
        industry=org.get("industry"),
        funding_stage=last_funding.get("type"),
        funding_amount=last_funding.get("amount"),
        tech_stack=org.get("technology_names", []),
        raw_apollo=payload,
    )


def _slugify(value: str) -> str:
    return "".join(c for c in value.lower().replace(" ", "") if c.isalnum())


async def enrich(raw: RawLead) -> EnrichedLead:
    return await EnricherService().enrich(raw)
