"""Pipeline orchestrator.

Runs Stages A–E in sequence for one campaign. Each stage updates the
campaign status so the dashboard can poll for progress without us having to
build a websocket layer for the demo.

Concurrency model:
- Stage A is one bulk fetch.
- Stages B (enrich) and C (qualify) fan out via ``asyncio.gather`` —
  per-call concurrency is gated upstream (httpx for Apollo, the Claude
  semaphore for the qualifier).
- Stage D (drafting) runs only on score≥threshold leads, also gathered.
- Stage E posts a Slack summary and marks the campaign complete.
"""

from __future__ import annotations

import asyncio
from uuid import UUID, uuid4

from src.config import Settings, get_settings
from src.db import repository
from src.db.client import Database
from src.models.campaign import Campaign, CampaignStats, CampaignStatus, ICPDefinition
from src.models.lead import (
    EmailDraft,
    EnrichedLead,
    Lead,
    LeadStatus,
    QualificationResult,
    RawLead,
)
from src.services.email_writer import EmailWriterService
from src.services.enricher import EnricherService
from src.services.notifier import SlackNotifier
from src.services.qualifier import QualifierService
from src.services.scraper import ScraperService
from src.utils.logging import bind_correlation_id, get_logger

log = get_logger(__name__)


class Pipeline:
    """End-to-end campaign runner."""

    def __init__(
        self,
        db: Database,
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.scraper = ScraperService(self.settings)
        self.enricher = EnricherService(self.settings)
        self.qualifier = QualifierService(self.settings, db)
        self.email_writer = EmailWriterService(self.settings, db)
        self.notifier = SlackNotifier(self.settings)

    # ------------------------------------------------------------------
    # Top-level entry point
    # ------------------------------------------------------------------
    async def run(self, campaign: Campaign) -> Campaign:
        """Run every stage for ``campaign``. Always returns the final state."""
        bind_correlation_id(campaign.correlation_id)
        log.info(
            "pipeline.start",
            campaign_id=str(campaign.id),
            name=campaign.name,
            lead_count=campaign.lead_count,
        )
        try:
            raw_leads = await self._stage_scrape(campaign)
            enriched = await self._stage_enrich(campaign, raw_leads)
            qualified = await self._stage_qualify(campaign, raw_leads, enriched)
            draft_count = await self._stage_drafts(campaign, qualified)

            stats = await self._stage_finalize(
                campaign, raw_leads, enriched, qualified, draft_count
            )
            await repository.update_campaign_stats(self.db, campaign.id, stats)
            await repository.update_campaign_status(
                self.db, campaign.id, CampaignStatus.COMPLETE
            )
            campaign.status = CampaignStatus.COMPLETE
            campaign.stats = stats
            await self.notifier.notify_campaign_complete(campaign)
            log.info(
                "pipeline.complete",
                campaign_id=str(campaign.id),
                qualified=stats.qualified_leads,
                drafts=stats.email_drafts,
            )
            return campaign
        except asyncio.CancelledError:
            log.warning("pipeline.cancelled", campaign_id=str(campaign.id))
            await repository.update_campaign_status(
                self.db,
                campaign.id,
                CampaignStatus.FAILED,
                error="campaign cancelled during application shutdown",
            )
            raise
        except Exception as exc:  # pragma: no cover — logging only
            log.exception("pipeline.failed", campaign_id=str(campaign.id))
            await repository.update_campaign_status(
                self.db, campaign.id, CampaignStatus.FAILED, error=str(exc)
            )
            await self.notifier.notify_campaign_failed(campaign, str(exc))
            raise

    # ------------------------------------------------------------------
    # Stages
    # ------------------------------------------------------------------
    async def _stage_scrape(self, campaign: Campaign) -> list[RawLead]:
        await repository.update_campaign_status(
            self.db, campaign.id, CampaignStatus.SCRAPING
        )
        leads = await self.scraper.scrape(
            campaign.id, campaign.icp, campaign.lead_count
        )
        persisted = await repository.insert_raw_leads(self.db, leads)
        log.info("pipeline.scraped", count=len(persisted))
        return persisted

    async def _stage_enrich(
        self, campaign: Campaign, raw_leads: list[RawLead]
    ) -> dict[UUID, EnrichedLead]:
        await repository.update_campaign_status(
            self.db, campaign.id, CampaignStatus.ENRICHING
        )

        async def _enrich_one(raw: RawLead) -> tuple[UUID, EnrichedLead]:
            enriched = await self.enricher.enrich(raw)
            persisted = await repository.insert_enriched_lead(self.db, enriched)
            assert raw.id is not None
            return raw.id, persisted

        results = await asyncio.gather(*[_enrich_one(r) for r in raw_leads])
        log.info("pipeline.enriched", count=len(results))
        return dict(results)

    async def _stage_qualify(
        self,
        campaign: Campaign,
        raw_leads: list[RawLead],
        enriched_by_raw: dict[UUID, EnrichedLead],
    ) -> list[tuple[RawLead, EnrichedLead, QualificationResult, Lead]]:
        await repository.update_campaign_status(
            self.db, campaign.id, CampaignStatus.QUALIFYING
        )

        async def _qualify_one(
            raw: RawLead,
        ) -> tuple[RawLead, EnrichedLead, QualificationResult, Lead]:
            assert raw.id is not None
            enriched = enriched_by_raw[raw.id]
            qualification = await self.qualifier.qualify(
                raw, enriched, campaign.icp, campaign_id=campaign.id
            )
            status = (
                LeadStatus.QUALIFIED
                if qualification.score >= self.settings.email_score_threshold
                else LeadStatus.REJECTED
            )
            lead = await repository.upsert_lead(
                self.db,
                campaign_id=campaign.id,
                raw=raw,
                enriched=enriched,
                score=qualification.score,
                reasoning=qualification.reasoning,
                hooks=qualification.hooks,
                recommended_angle=qualification.recommended_angle,
                status=status,
            )
            return raw, enriched, qualification, lead

        results = await asyncio.gather(*[_qualify_one(r) for r in raw_leads])
        log.info("pipeline.qualified", count=len(results))
        return list(results)

    async def _stage_drafts(
        self,
        campaign: Campaign,
        qualified: list[tuple[RawLead, EnrichedLead, QualificationResult, Lead]],
    ) -> int:
        await repository.update_campaign_status(
            self.db, campaign.id, CampaignStatus.DRAFTING
        )
        threshold = self.settings.email_score_threshold
        eligible = [t for t in qualified if t[2].score >= threshold]

        async def _draft_one(
            raw: RawLead,
            enriched: EnrichedLead,
            qual: QualificationResult,
            lead: Lead,
        ) -> int:
            drafts: list[EmailDraft] = await self.email_writer.write(
                raw, enriched, qual, campaign_id=campaign.id
            )
            assert lead.id is not None
            await repository.update_lead_drafts(
                self.db, lead.id, drafts, status=LeadStatus.READY_FOR_REVIEW
            )
            return len(drafts)

        counts = await asyncio.gather(
            *[_draft_one(r, e, q, lead) for r, e, q, lead in eligible]
        )
        total = sum(counts)
        log.info("pipeline.drafted", leads=len(eligible), drafts=total)
        return total

    async def _stage_finalize(
        self,
        campaign: Campaign,
        raw_leads: list[RawLead],
        enriched_by_raw: dict[UUID, EnrichedLead],
        qualified: list[tuple[RawLead, EnrichedLead, QualificationResult, Lead]],
        draft_count: int,
    ) -> CampaignStats:
        threshold = self.settings.email_score_threshold
        scores = [q.score for _, _, q, _ in qualified]
        avg = round(sum(scores) / len(scores), 2) if scores else None
        usage = await repository.usage_summary(self.db, campaign.id)
        return CampaignStats(
            raw_leads=len(raw_leads),
            enriched_leads=len(enriched_by_raw),
            qualified_leads=sum(1 for s in scores if s >= threshold),
            email_drafts=draft_count,
            avg_score=avg,
            total_tokens=usage["total_input_tokens"] + usage["total_output_tokens"],
            total_cost_usd=usage["total_cost_usd"],
        )


# ---------------------------------------------------------------------------
# Convenience helpers used by the API and CLI
# ---------------------------------------------------------------------------
# Hold strong references to background tasks so they aren't GC'd mid-flight.
# https://docs.python.org/3/library/asyncio-task.html#asyncio.create_task
_BACKGROUND_TASKS: set[asyncio.Task[Campaign]] = set()


def _campaign_task_done(task: asyncio.Task[Campaign]) -> None:
    """Release a completed task and consume its already-logged exception."""
    _BACKGROUND_TASKS.discard(task)
    if not task.cancelled():
        task.exception()


async def launch_campaign(
    db: Database,
    *,
    name: str,
    icp: ICPDefinition,
    lead_count: int,
    settings: Settings | None = None,
) -> Campaign:
    """Insert a campaign row and kick off the pipeline as a background task."""
    correlation_id = f"camp-{uuid4().hex[:12]}"
    campaign = await repository.create_campaign(
        db,
        name=name,
        icp=icp,
        lead_count=lead_count,
        correlation_id=correlation_id,
    )
    pipeline = Pipeline(db, settings)
    task = asyncio.create_task(pipeline.run(campaign))
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_campaign_task_done)
    return campaign


async def shutdown_campaign_tasks(timeout: float = 10.0) -> None:
    """Let active campaigns finish, then cancel work before DB shutdown."""
    tasks = list(_BACKGROUND_TASKS)
    if not tasks:
        return
    _, pending = await asyncio.wait(tasks, timeout=timeout)
    for task in pending:
        task.cancel()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)


async def run_campaign_sync(
    db: Database,
    *,
    name: str,
    icp: ICPDefinition,
    lead_count: int,
    settings: Settings | None = None,
) -> Campaign:
    """Run a campaign and await completion. Used by the CLI demo path."""
    correlation_id = f"camp-{uuid4().hex[:12]}"
    campaign = await repository.create_campaign(
        db,
        name=name,
        icp=icp,
        lead_count=lead_count,
        correlation_id=correlation_id,
    )
    pipeline = Pipeline(db, settings)
    return await pipeline.run(campaign)
