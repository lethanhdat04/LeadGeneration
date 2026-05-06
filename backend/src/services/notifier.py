"""Slack webhook notifications.

We post a single summary card at the end of each campaign run. If the
``SLACK_WEBHOOK_URL`` env var is empty the notifier silently no-ops — that
keeps the demo flow clean without forcing every developer to wire up a
fake webhook.
"""

from __future__ import annotations

import httpx

from src.config import Settings, get_settings
from src.models.campaign import Campaign
from src.utils.logging import get_logger
from src.utils.retry import async_retrying

log = get_logger(__name__)


class SlackNotifier:
    """Post-completion summary poster."""

    def __init__(
        self,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client

    async def notify_campaign_complete(self, campaign: Campaign) -> None:
        if not self.settings.slack_enabled:
            log.info("slack.skipped", reason="webhook_url_unset")
            return

        text = (
            f":white_check_mark: *Campaign {campaign.name}* complete: "
            f"{campaign.stats.raw_leads} leads processed, "
            f"{campaign.stats.qualified_leads} qualified (score≥7), "
            f"{campaign.stats.email_drafts} email drafts ready."
        )
        await self._post({"text": text})

    async def notify_campaign_failed(self, campaign: Campaign, error: str) -> None:
        if not self.settings.slack_enabled:
            return
        text = (
            f":x: *Campaign {campaign.name} failed* (id={campaign.id}): {error}"
        )
        await self._post({"text": text})

    async def _post(self, payload: dict[str, str]) -> None:
        client = self._client or httpx.AsyncClient(timeout=10.0)
        try:
            async for attempt in async_retrying(retry_on=(httpx.HTTPError,)):
                with attempt:
                    resp = await client.post(self.settings.slack_webhook_url, json=payload)
                    resp.raise_for_status()
        finally:
            if self._client is None:
                await client.aclose()
