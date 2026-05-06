"""Slack notifier — disabled when webhook is unset."""

from __future__ import annotations

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from src.config import get_settings
from src.models.campaign import Campaign, CampaignStats, CampaignStatus, ICPDefinition
from src.services.notifier import SlackNotifier


def _campaign() -> Campaign:
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    return Campaign(
        id=uuid4(),
        name="t",
        icp=ICPDefinition(
            target_roles=["CTO"], company_size="10-50", industries=["SaaS"]
        ),
        lead_count=5,
        status=CampaignStatus.COMPLETE,
        correlation_id="cid",
        stats=CampaignStats(raw_leads=5, qualified_leads=3, email_drafts=9),
        created_at=now,
        updated_at=now,
    )


async def test_notifier_skips_when_webhook_unset() -> None:
    get_settings.cache_clear()
    notifier = SlackNotifier()
    # No exception, no network — silent no-op.
    await notifier.notify_campaign_complete(_campaign())


async def test_notifier_posts_when_webhook_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.example/x")
    get_settings.cache_clear()

    posts: list[dict] = []

    class _MockClient:
        async def post(self, url: str, json: dict) -> "_MockResp":
            posts.append({"url": url, "json": json})
            return _MockResp()

        async def aclose(self) -> None: ...

    class _MockResp:
        def raise_for_status(self) -> None: ...

    notifier = SlackNotifier(client=_MockClient())  # type: ignore[arg-type]
    await notifier.notify_campaign_complete(_campaign())
    assert len(posts) == 1
    assert "qualified" in posts[0]["json"]["text"]
