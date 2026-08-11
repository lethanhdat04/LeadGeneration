"""Pydantic model validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.models.campaign import CampaignCreate, ICPDefinition
from src.models.lead import EmailDraft, QualificationResult


class TestICP:
    def test_minimum_valid(self) -> None:
        icp = ICPDefinition(
            target_roles=["CTO"],
            company_size="10-50",
            industries=["SaaS"],
        )
        assert icp.geography == ["United States"]
        assert icp.signals == []

    def test_target_roles_required(self) -> None:
        with pytest.raises(ValidationError):
            ICPDefinition(target_roles=[], company_size="10-50", industries=["SaaS"])


class TestCampaignCreate:
    def test_to_icp(self) -> None:
        body = CampaignCreate(
            name="Q1",
            target_roles=["CTO"],
            company_size="10-50",
            industries=["SaaS"],
            geography=["US"],
            signals=["raised Series A"],
            lead_count=25,
        )
        icp = body.to_icp()
        assert icp.target_roles == ["CTO"]
        assert icp.signals == ["raised Series A"]

    def test_input_is_trimmed_and_deduplicated(self) -> None:
        body = CampaignCreate(
            name="  Q1 SaaS  ",
            target_roles=[" CTO ", "CTO", ""],
            company_size=" 10-50 ",
            industries=[" SaaS ", "SaaS"],
            geography=[" US "],
            signals=[" hiring ", "hiring"],
        )
        assert body.name == "Q1 SaaS"
        assert body.company_size == "10-50"
        assert body.target_roles == ["CTO"]
        assert body.industries == ["SaaS"]
        assert body.signals == ["hiring"]

    def test_blank_required_values_are_rejected(self) -> None:
        with pytest.raises(ValidationError):
            CampaignCreate(
                name=" ",
                target_roles=[" "],
                company_size=" ",
                industries=[" "],
            )

    def test_lead_count_bounds(self) -> None:
        with pytest.raises(ValidationError):
            CampaignCreate(
                name="x",
                target_roles=["CTO"],
                company_size="10-50",
                industries=["SaaS"],
                lead_count=0,
            )
        with pytest.raises(ValidationError):
            CampaignCreate(
                name="x",
                target_roles=["CTO"],
                company_size="10-50",
                industries=["SaaS"],
                lead_count=10_000,
            )


class TestQualificationResult:
    def test_score_range(self) -> None:
        with pytest.raises(ValidationError):
            QualificationResult(
                score=11,
                reasoning="x" * 20,
                hooks=["a"],
                recommended_angle="value_prop",
            )

    def test_hooks_stripped(self) -> None:
        q = QualificationResult(
            score=8,
            reasoning="Strong ICP fit example reasoning text.",
            hooks=["  hook one  ", "", "hook two"],
            recommended_angle="value_prop",
        )
        assert q.hooks == ["hook one", "hook two"]


class TestEmailDraft:
    def test_word_count_auto(self) -> None:
        d = EmailDraft(
            variant=1,
            angle="value_prop",
            subject="hello there friend",
            body="one two three four five",
        )
        assert d.word_count == 5
