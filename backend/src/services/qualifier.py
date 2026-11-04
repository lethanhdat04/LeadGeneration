"""Stage C — Score and qualify leads with Claude.

The qualifier asks Claude to rate ICP fit on a 1–10 scale, give two
sentences of reasoning, surface up to three concrete personalization hooks,
and pick a recommended outreach angle. We use Anthropic's tool-use feature
to force structured JSON output that exactly matches ``QualificationResult``.
"""

from __future__ import annotations

import json
import re
from typing import Any
from uuid import UUID

from src.config import Settings, get_settings
from src.db.client import Database
from src.models.campaign import ICPDefinition
from src.models.lead import EnrichedLead, QualificationResult, RawLead, RecommendedAngle
from src.services._claude import (
    ClaudeCallResult,
    call_with_tool,
    maybe_log_usage,
)
from src.utils.logging import get_logger

log = get_logger(__name__)


_QUALIFY_TOOL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "score": {
            "type": "integer",
            "minimum": 1,
            "maximum": 10,
            "description": "ICP fit 1 (worst) to 10 (best).",
        },
        "reasoning": {
            "type": "string",
            "minLength": 10,
            "description": "Exactly two sentences explaining the score.",
        },
        "hooks": {
            "type": "array",
            "minItems": 1,
            "maxItems": 5,
            "items": {"type": "string", "minLength": 4},
            "description": "Concrete, fact-based personalization hooks.",
        },
        "recommended_angle": {
            "type": "string",
            "enum": ["pain_point", "social_proof", "curiosity", "value_prop"],
        },
    },
    "required": ["score", "reasoning", "hooks", "recommended_angle"],
    "additionalProperties": False,
}


SYSTEM_PROMPT = """You are an SDR-grade lead qualification analyst.

Given an Ideal Customer Profile (ICP) and one prospect (with their company
context, role, recent signals, and tech stack) you must:

1. Assign an integer 1–10 score for ICP fit. Be calibrated:
   - 9–10: textbook fit on role, size, signals.
   - 7–8: good fit, one or two soft mismatches.
   - 5–6: borderline; outreach possible but lower priority.
   - 1–4: clearly off-ICP — be willing to score this low.

2. Provide reasoning in *two sentences* (no more) explaining the score.

3. Extract 1–3 personalization hooks. Each hook must be a concrete fact
   from the prospect data — not a generic flattery line. Prefer recent
   funding, hiring signals, named tooling, or quoted posts.

4. Recommend an outreach angle from: pain_point, social_proof, curiosity,
   value_prop. Pick the one most likely to land for THIS prospect.

Always emit your output via the `record_qualification` tool — never as
free text. If a field is unknowable from the prospect data, infer
conservatively rather than fabricating."""


class QualifierService:
    """Score a single enriched lead against the campaign's ICP."""

    def __init__(
        self,
        settings: Settings | None = None,
        db: Database | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.db = db

    async def qualify(
        self,
        raw: RawLead,
        enriched: EnrichedLead,
        icp: ICPDefinition,
        *,
        campaign_id: UUID | None = None,
    ) -> QualificationResult:
        if self.settings.is_demo:
            return _mock_qualify(raw, enriched, icp)

        prompt = _render_prompt(raw, enriched, icp)
        result: ClaudeCallResult = await call_with_tool(
            system=SYSTEM_PROMPT,
            user_message=prompt,
            tool_name="record_qualification",
            tool_description=(
                "Record the qualification score and personalization hooks for a single prospect."
            ),
            tool_schema=_QUALIFY_TOOL_SCHEMA,
            settings=self.settings,
            max_tokens=512,
        )
        await maybe_log_usage(
            self.db, stage="qualify", campaign_id=campaign_id, result=result
        )
        return QualificationResult(**result.content)


def _render_prompt(raw: RawLead, enriched: EnrichedLead, icp: ICPDefinition) -> str:
    """Build the user message Claude sees for one prospect."""
    return json.dumps(
        {
            "icp": icp.model_dump(),
            "prospect": {
                "full_name": raw.full_name,
                "title": raw.title,
                "company": raw.company,
                "location": raw.location,
                "linkedin_url": raw.linkedin_url,
                "industry": enriched.industry,
                "company_size": enriched.company_size,
                "funding_stage": enriched.funding_stage,
                "funding_amount": enriched.funding_amount,
                "tech_stack": enriched.tech_stack,
                "scrape_payload": raw.payload,
            },
        },
        indent=2,
        default=str,
    )


# ---------------------------------------------------------------------------
# Mock qualifier — used in demo mode and tests.
# ---------------------------------------------------------------------------
def _mock_qualify(
    raw: RawLead, enriched: EnrichedLead, icp: ICPDefinition
) -> QualificationResult:
    """Heuristic scoring that's deterministic and *plausible*.

    We weight role match, size match, funding signals, and the presence of
    target signals/tech. The numbers don't matter for correctness — they
    matter for whether the demo *looks* sensible. We've tuned it so a
    typical demo run produces a usable score distribution rather than
    everyone-gets-an-8.
    """
    score = 4

    # Role match on whole words: a plain substring test matched "CTO" inside "Director".
    matched_role = _matched_role(raw.title, icp.target_roles)
    role_match = matched_role is not None
    if role_match:
        score += 2

    # Industry match
    if enriched.industry and any(
        ind.lower() in enriched.industry.lower() for ind in icp.industries
    ):
        score += 1

    # Funding signal
    if enriched.funding_stage and any(
        sig in enriched.funding_stage for sig in ("Series A", "Series B")
    ):
        score += 1

    # Tech stack alignment (treat any modern tooling as a small positive)
    if enriched.tech_stack and len(enriched.tech_stack) >= 4:
        score += 1

    # Hiring/post signal
    post = (raw.payload or {}).get("recent_post", "") if raw.payload else ""
    if any(
        any(sig.lower() in post.lower() for sig in icp.signals)
        for _ in [None]
    ):
        score += 1

    score = max(1, min(10, score))

    hooks: list[str] = []
    if enriched.funding_stage and enriched.funding_amount:
        hooks.append(
            f"Recently closed {enriched.funding_amount} {enriched.funding_stage}"
        )
    if post:
        hooks.append(f'Posted: "{post[:120]}"')
    if enriched.tech_stack:
        hooks.append(
            f"Tech stack includes {', '.join(enriched.tech_stack[:3])}"
        )
    if not hooks:
        hooks.append(f"{raw.title or 'Senior leader'} at {raw.company}")

    angle: RecommendedAngle = (
        "social_proof"
        if (enriched.funding_stage and "Series" in enriched.funding_stage)
        else "value_prop"
        if score >= 7
        else "curiosity"
    )

    reasoning = _mock_reasoning(score, matched_role, enriched)

    return QualificationResult(
        score=score,
        reasoning=reasoning,
        hooks=hooks[:3],
        recommended_angle=angle,
    )


def _matched_role(title: str | None, targets: list[str]) -> str | None:
    if not title:
        return None
    for target in targets:
        if re.search(rf"\b{re.escape(target)}\b", title, re.IGNORECASE):
            return target
    return None


def _mock_reasoning(score: int, matched_role: str | None, enriched: EnrichedLead) -> str:
    fit_word = (
        "Strong"
        if score >= 8
        else "Solid" if score >= 6 else "Marginal" if score >= 4 else "Weak"
    )
    role_phrase = (
        f"title matches the target role {matched_role}"
        if matched_role
        else "role is adjacent rather than core to the ICP"
    )
    funding_phrase = (
        f"the recent {enriched.funding_stage} round suggests budget for new tooling"
        if enriched.funding_stage and "Series" in enriched.funding_stage
        else "no recent funding event was found in the data"
    )
    return f"{fit_word} ICP fit — {role_phrase}. Additionally, {funding_phrase}."
