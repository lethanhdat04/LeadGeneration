"""Email writer tests."""

from __future__ import annotations

from uuid import uuid4

import pytest

from src.models.lead import EnrichedLead, QualificationResult, RawLead
from src.services.email_writer import EmailWriterService, _choose_angles


@pytest.fixture
def raw() -> RawLead:
    return RawLead(
        campaign_id=uuid4(),
        full_name="Jane Doe",
        title="CTO",
        company="Acme",
        payload={},
    )


@pytest.fixture
def enriched() -> EnrichedLead:
    return EnrichedLead(
        raw_lead_id=uuid4(),
        campaign_id=uuid4(),
        industry="SaaS",
        company_size="11-50",
        funding_stage="Series A",
        funding_amount="$5M",
        tech_stack=["Stripe", "Datadog"],
    )


@pytest.fixture
def qualification() -> QualificationResult:
    return QualificationResult(
        score=9,
        reasoning="Strong fit. Series A signal is fresh.",
        hooks=[
            "Recently closed $5M Series A",
            "Tech stack includes Stripe, Datadog",
            "CTO at Acme",
        ],
        recommended_angle="social_proof",
    )


def test_choose_angles_anchors_recommended() -> None:
    angles = _choose_angles("pain_point")
    assert angles[0] == "pain_point"
    assert len(angles) == 3
    assert len(set(angles)) == 3


async def test_demo_drafts_count_and_constraints(
    raw: RawLead, enriched: EnrichedLead, qualification: QualificationResult
) -> None:
    drafts = await EmailWriterService().write(raw, enriched, qualification)
    assert len(drafts) == 3
    for d in drafts:
        # Soft-CTA gate: must mention 15-min call.
        assert "15-min call" in d.body
        # Body length: under 100 words.
        assert d.word_count <= 100
        # Subject not empty, not too long.
        assert 0 < len(d.subject) <= 140


async def test_drafts_reference_at_least_two_hooks(
    raw: RawLead, enriched: EnrichedLead, qualification: QualificationResult
) -> None:
    drafts = await EmailWriterService().write(raw, enriched, qualification)
    for d in drafts:
        body = d.body.lower()
        # Each hook contributes at least one anchor word; require >=2 hits.
        anchors = [h.lower().split()[0] for h in qualification.hooks]
        hits = sum(1 for a in anchors if a in body)
        assert hits >= 2, f"draft v{d.variant} only references {hits} hooks: {body}"


async def test_first_variant_uses_recommended_angle(
    raw: RawLead, enriched: EnrichedLead, qualification: QualificationResult
) -> None:
    drafts = await EmailWriterService().write(raw, enriched, qualification)
    assert drafts[0].angle == qualification.recommended_angle


def test_hook_sentences_keep_casing_and_read_naturally() -> None:
    from src.services.email_writer import _hook_sentence

    assert _hook_sentence("Recently closed $8M Series A") == (
        "Congrats on the recently closed $8M Series A."
    )
    assert _hook_sentence('Posted: "Lessons from migrating off Heroku."') == (
        'I enjoyed your post "Lessons from migrating off Heroku."'
    )
    assert "Notion, PostgreSQL" in _hook_sentence("Tech stack includes Notion, PostgreSQL")
