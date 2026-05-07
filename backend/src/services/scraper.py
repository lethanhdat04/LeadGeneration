"""Stage A — Scrape leads.

Wraps an Apify actor (LinkedIn Sales Navigator) but is structured so the
real call and the demo/test mock share the same boundary. The mock is
realistic enough that the rest of the pipeline gets exercised end-to-end.
"""

from __future__ import annotations

import asyncio
import json
import random
from pathlib import Path
from typing import Any
from uuid import UUID

from apify_client import ApifyClientAsync
from faker import Faker

from src.config import Settings, get_settings
from src.models.campaign import ICPDefinition
from src.models.lead import RawLead
from src.utils.logging import get_logger
from src.utils.retry import async_retrying

log = get_logger(__name__)

FIXTURES_DIR = Path(__file__).resolve().parents[2] / "fixtures"
LINKEDIN_FIXTURE = FIXTURES_DIR / "linkedin_leads.json"


class ScraperService:
    """Front door to the LinkedIn scraper.

    In demo mode (or when an API token is missing) we deterministically
    synthesize leads using ``Faker`` plus a JSON fixture. In production we
    invoke the configured Apify actor and stream its dataset.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def scrape(
        self, campaign_id: UUID, icp: ICPDefinition, lead_count: int
    ) -> list[RawLead]:
        """Return ``lead_count`` raw leads matching ``icp``.

        Demo path is sync-fast; production path retries with exponential
        backoff. Either way the caller gets ``RawLead`` objects.
        """
        if self.settings.is_demo:
            log.info(
                "scraper.demo", campaign_id=str(campaign_id), lead_count=lead_count
            )
            return _synthesize_leads(campaign_id, icp, lead_count)

        async for attempt in async_retrying(retry_on=(RuntimeError, TimeoutError)):
            with attempt:
                items = await self._call_apify(icp, lead_count)
                return [_apify_item_to_lead(campaign_id, item) for item in items]
        return []

    async def _call_apify(self, icp: ICPDefinition, lead_count: int) -> list[dict[str, Any]]:
        """Run the configured actor and return its dataset items."""
        client = ApifyClientAsync(self.settings.apify_api_token)
        actor = client.actor(self.settings.apify_linkedin_actor)
        run = await actor.call(
            run_input={
                "search_titles": icp.target_roles,
                "search_industries": icp.industries,
                "search_locations": icp.geography,
                "company_size": icp.company_size,
                "max_items": lead_count,
            },
            timeout_secs=300,
        )
        if not run or "defaultDatasetId" not in run:
            raise RuntimeError(f"apify run missing dataset: {run!r}")
        dataset = client.dataset(run["defaultDatasetId"])
        items = await dataset.list_items(limit=lead_count)
        return list(items.items)


# ---------------------------------------------------------------------------
# Mock data generation
# ---------------------------------------------------------------------------
def _load_fixture() -> list[dict[str, Any]]:
    if LINKEDIN_FIXTURE.exists():
        try:
            data: list[dict[str, Any]] = json.loads(LINKEDIN_FIXTURE.read_text())
            return data
        except (json.JSONDecodeError, OSError):
            return []
    return []


def _synthesize_leads(
    campaign_id: UUID, icp: ICPDefinition, lead_count: int
) -> list[RawLead]:
    """Build ``lead_count`` leads using fixtures first, faker as fallback."""
    fixture_pool = _load_fixture()
    rng = random.Random(str(campaign_id))  # deterministic per campaign
    fake = Faker()
    Faker.seed(int.from_bytes(campaign_id.bytes[:4], "big"))

    leads: list[RawLead] = []
    for i in range(lead_count):
        if fixture_pool and i < len(fixture_pool):
            base = dict(fixture_pool[i])
        else:
            base = _faker_lead(fake, icp, rng)

        # Bias roles/industries toward the ICP so qualifier scores don't all
        # collapse to the same number.
        base.setdefault("title", rng.choice(icp.target_roles))
        base.setdefault("industry", rng.choice(icp.industries))
        base.setdefault("location", rng.choice(icp.geography))

        leads.append(
            RawLead(
                campaign_id=campaign_id,
                source="apify_linkedin_demo",
                full_name=base["full_name"],
                title=base.get("title"),
                company=base["company"],
                linkedin_url=base.get("linkedin_url"),
                location=base.get("location"),
                payload=base,
            )
        )
    return leads


def _faker_lead(fake: Faker, icp: ICPDefinition, rng: random.Random) -> dict[str, Any]:
    full_name = fake.name()
    company = fake.company().rstrip(".,")
    title = rng.choice(icp.target_roles)
    return {
        "full_name": full_name,
        "title": title,
        "company": company,
        "company_domain": _slug(company) + ".com",
        "linkedin_url": f"https://linkedin.com/in/{_slug(full_name)}-{rng.randint(1000, 9999)}",
        "location": rng.choice(icp.geography),
        "industry": rng.choice(icp.industries),
        "headline": f"{title} at {company}",
        "about": fake.paragraph(nb_sentences=2),
        "recent_post": rng.choice(
            [
                "Excited to share we just closed our Series A!",
                "We're hiring senior engineers — DM me.",
                "Reflections on scaling our infra past 1M req/min.",
                "How we cut our AWS bill 40% without lowering availability.",
                "Joined as VP Engineering — week one notes.",
            ]
        ),
    }


def _slug(value: str) -> str:
    return "-".join(value.lower().split())


def _apify_item_to_lead(campaign_id: UUID, item: dict[str, Any]) -> RawLead:
    """Adapt an Apify dataset item to our internal ``RawLead`` shape."""
    return RawLead(
        campaign_id=campaign_id,
        source="apify_linkedin",
        full_name=(
            item.get("fullName")
            or item.get("full_name")
            or f"{item.get('firstName', '')} {item.get('lastName', '')}".strip()
            or "Unknown"
        ),
        title=item.get("title") or item.get("jobTitle"),
        company=item.get("company") or item.get("companyName") or "Unknown",
        linkedin_url=item.get("profileUrl") or item.get("linkedin_url"),
        location=item.get("location"),
        payload=item,
    )


# Tiny convenience wrapper used by callers that don't want to instantiate the
# service (mostly tests and the CLI demo path).
async def scrape(
    campaign_id: UUID, icp: ICPDefinition, lead_count: int
) -> list[RawLead]:
    service = ScraperService()
    return await service.scrape(campaign_id, icp, lead_count)


# Belt-and-suspenders so async test runners don't spin forever if a mock
# accidentally returns a coroutine instead of awaiting.
async def _safety_check() -> None:  # pragma: no cover
    await asyncio.sleep(0)
