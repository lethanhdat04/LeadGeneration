"""Qualifier service tests — mock heuristics + Claude tool-use path."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.models.campaign import ICPDefinition
from src.models.lead import EnrichedLead, RawLead
from src.services import _claude
from src.services.qualifier import QualifierService


@pytest.fixture
def icp() -> ICPDefinition:
    return ICPDefinition(
        target_roles=["CTO"],
        company_size="10-50",
        industries=["SaaS"],
        signals=["raised Series A"],
    )


def _make_raw(title: str, company: str = "Acme") -> RawLead:
    return RawLead(
        campaign_id=uuid4(),
        full_name="Jane Doe",
        title=title,
        company=company,
        payload={"recent_post": "We just raised a Series A"},
    )


def _make_enriched(funding: str | None = "Series A") -> EnrichedLead:
    return EnrichedLead(
        raw_lead_id=uuid4(),
        campaign_id=uuid4(),
        industry="SaaS",
        company_size="11-50",
        funding_stage=funding,
        funding_amount="$5M",
        tech_stack=["AWS", "Postgres", "Stripe", "Datadog"],
    )


class TestMockQualify:
    async def test_strong_fit_scores_high(self, icp: ICPDefinition) -> None:
        result = await QualifierService().qualify(
            _make_raw("CTO"), _make_enriched(), icp
        )
        assert result.score >= 7
        assert len(result.hooks) >= 1
        assert result.recommended_angle in {
            "social_proof",
            "value_prop",
            "curiosity",
            "pain_point",
        }

    async def test_weak_fit_scores_low(self, icp: ICPDefinition) -> None:
        # Off-role, no industry match, no funding, sparse stack.
        raw = RawLead(
            campaign_id=uuid4(),
            full_name="Bob Smith",
            title="Designer",
            company="Foo",
            payload={"recent_post": "loving the new MacBook"},
        )
        enriched = EnrichedLead(
            raw_lead_id=uuid4(),
            campaign_id=uuid4(),
            industry="Fashion",
            company_size="500-1000",
            funding_stage=None,
            tech_stack=[],
        )
        result = await QualifierService().qualify(raw, enriched, icp)
        assert result.score < 7

    async def test_two_sentence_reasoning(self, icp: ICPDefinition) -> None:
        result = await QualifierService().qualify(
            _make_raw("CTO"), _make_enriched(), icp
        )
        sentences = [s for s in result.reasoning.split(".") if s.strip()]
        assert len(sentences) == 2


class TestClaudeQualify:
    """When demo_mode is off, the qualifier hits Claude through tool-use."""

    async def test_tool_use_round_trip(
        self, monkeypatch: pytest.MonkeyPatch, icp: ICPDefinition
    ) -> None:
        # Switch settings to "non-demo" so the live code path runs.
        from src.config import get_settings

        get_settings.cache_clear()
        monkeypatch.setenv("DEMO_MODE", "false")
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-LIVE")

        # Build a fake AsyncAnthropic client that returns a tool_use block.
        fake_client = MagicMock()
        fake_message = _fake_tool_message(
            tool_name="record_qualification",
            tool_input={
                "score": 9,
                "reasoning": "Strong ICP fit due to direct role match. Recent Series A funding indicates budget.",
                "hooks": ["Just raised $5M Series A", "Uses Datadog for observability"],
                "recommended_angle": "social_proof",
            },
            input_tokens=100,
            output_tokens=80,
        )
        fake_client.messages.create = AsyncMock(return_value=fake_message)
        _claude.set_client(fake_client)
        try:
            result = await QualifierService().qualify(
                _make_raw("CTO"), _make_enriched(), icp, campaign_id=uuid4()
            )
        finally:
            _claude.set_client(MagicMock())  # reset
        assert result.score == 9
        assert "Series A" in result.hooks[0]
        assert result.recommended_angle == "social_proof"


# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------
def _fake_tool_message(
    *, tool_name: str, tool_input: dict[str, Any], input_tokens: int, output_tokens: int
) -> Any:
    """Build a duck-typed Anthropic Message with one ToolUseBlock."""
    from anthropic.types import ToolUseBlock

    msg = MagicMock()
    msg.content = [
        ToolUseBlock(
            type="tool_use",
            id="toolu_test",
            name=tool_name,
            input=tool_input,
        )
    ]
    msg.usage = MagicMock(input_tokens=input_tokens, output_tokens=output_tokens)
    return msg


def test_role_match_uses_whole_words() -> None:
    from src.services.qualifier import _matched_role

    # "Director" contains the letters "cto"; it must not count as a CTO match.
    assert _matched_role("Director of Engineering", ["CTO"]) is None
    assert _matched_role("Co-founder & CTO", ["CTO", "VP Engineering"]) == "CTO"
    assert _matched_role("VP Engineering", ["CTO", "VP Engineering"]) == "VP Engineering"
