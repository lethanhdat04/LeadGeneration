"""Stage D — Generate three personalized email variants per qualified lead.

Each variant uses a distinct angle (pain_point, social_proof, curiosity,
value_prop) and must:
  * Reference at least 2 personalization hooks
  * Stay under 100 words in the body
  * End with a soft CTA (15-min call)
  * Have a separate subject line

Like the qualifier, we use Claude tool-use to enforce a structured
``EmailDraft`` schema rather than parsing free text.
"""

from __future__ import annotations

import json
import random
from typing import Any
from uuid import UUID

from src.config import Settings, get_settings
from src.db.client import Database
from src.models.lead import (
    EmailDraft,
    EnrichedLead,
    QualificationResult,
    RawLead,
    RecommendedAngle,
)
from src.services._claude import (
    ClaudeCallResult,
    call_with_tool,
    maybe_log_usage,
)
from src.utils.logging import get_logger

log = get_logger(__name__)


_DRAFT_TOOL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "drafts": {
            "type": "array",
            "minItems": 3,
            "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {
                    "variant": {"type": "integer", "minimum": 1, "maximum": 3},
                    "angle": {
                        "type": "string",
                        "enum": ["pain_point", "social_proof", "curiosity", "value_prop"],
                    },
                    "subject": {"type": "string", "minLength": 1, "maxLength": 140},
                    "body": {
                        "type": "string",
                        "minLength": 1,
                        "maxLength": 1200,
                        "description": "Plain text email body, under 100 words.",
                    },
                },
                "required": ["variant", "angle", "subject", "body"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["drafts"],
    "additionalProperties": False,
}


SYSTEM_PROMPT = """You are a senior B2B SDR who writes high-conversion cold
emails for SaaS sales teams. Your style:

- Specific over generic. Reference concrete facts the prospect would
  recognize as theirs (recent funding, named tooling, exact post text).
- Short over long. Bodies must stay under 100 words.
- Soft over salesy. Always end with a 15-min call ask, never harder.
- One subject line per variant — punchy, lowercase, under 60 characters,
  no clickbait, no emojis.

You will be given the prospect, their hooks, and three angles to write
under (pain_point, social_proof, curiosity, value_prop). Produce exactly
three drafts, one per requested angle. Each draft must reference at least
two of the supplied hooks verbatim or near-verbatim.

Always output via the `submit_drafts` tool — never as free text."""


# Stable angle rotation — pulled out so tests can assert it.
DEFAULT_VARIANT_ANGLES: list[RecommendedAngle] = [
    "pain_point",
    "social_proof",
    "value_prop",
]


class EmailWriterService:
    """Generate three personalized email drafts per qualified lead."""

    def __init__(
        self,
        settings: Settings | None = None,
        db: Database | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.db = db

    async def write(
        self,
        raw: RawLead,
        enriched: EnrichedLead,
        qualification: QualificationResult,
        *,
        campaign_id: UUID | None = None,
    ) -> list[EmailDraft]:
        angles = _choose_angles(qualification.recommended_angle)

        if self.settings.is_demo:
            return _mock_drafts(raw, enriched, qualification, angles)

        prompt = _render_prompt(raw, enriched, qualification, angles)
        result: ClaudeCallResult = await call_with_tool(
            system=SYSTEM_PROMPT,
            user_message=prompt,
            tool_name="submit_drafts",
            tool_description="Submit exactly three personalized cold email drafts.",
            tool_schema=_DRAFT_TOOL_SCHEMA,
            settings=self.settings,
            max_tokens=1024,
        )
        await maybe_log_usage(
            self.db, stage="email_draft", campaign_id=campaign_id, result=result
        )
        drafts = result.content.get("drafts", [])
        return [EmailDraft(**d) for d in drafts]


def _choose_angles(recommended: RecommendedAngle) -> list[RecommendedAngle]:
    """Anchor the first variant to the recommended angle, then rotate."""
    base: list[RecommendedAngle] = ["pain_point", "social_proof", "curiosity", "value_prop"]
    others = [a for a in base if a != recommended]
    return [recommended, *others[:2]]


def _render_prompt(
    raw: RawLead,
    enriched: EnrichedLead,
    qualification: QualificationResult,
    angles: list[RecommendedAngle],
) -> str:
    return json.dumps(
        {
            "prospect": {
                "full_name": raw.full_name,
                "first_name": raw.full_name.split(" ", 1)[0],
                "title": raw.title,
                "company": raw.company,
                "industry": enriched.industry,
                "company_size": enriched.company_size,
                "funding_stage": enriched.funding_stage,
                "funding_amount": enriched.funding_amount,
                "tech_stack": enriched.tech_stack,
            },
            "qualification": qualification.model_dump(),
            "instructions": {
                "angles_in_order": angles,
                "max_body_words": 100,
                "required_hook_count": 2,
                "cta": "soft, 15-min call",
            },
        },
        indent=2,
        default=str,
    )


# ---------------------------------------------------------------------------
# Mock drafts — deterministic, plausible-looking copy
# ---------------------------------------------------------------------------
def _mock_drafts(
    raw: RawLead,
    enriched: EnrichedLead,
    qualification: QualificationResult,
    angles: list[RecommendedAngle],
) -> list[EmailDraft]:
    rng = random.Random(f"{raw.full_name}|{raw.company}|drafts")
    first_name = raw.full_name.split(" ", 1)[0]
    hooks = qualification.hooks or [f"{raw.title} at {raw.company}"]
    primary_hook = hooks[0]
    secondary_hook = hooks[1] if len(hooks) > 1 else hooks[0]

    drafts: list[EmailDraft] = []
    for i, angle in enumerate(angles, start=1):
        subject = _mock_subject(angle, raw, enriched, rng)
        body = _mock_body(angle, first_name, raw, enriched, primary_hook, secondary_hook)
        drafts.append(
            EmailDraft(
                variant=i,
                angle=angle,
                subject=subject,
                body=body,
                word_count=len(body.split()),
            )
        )
    return drafts


def _mock_subject(
    angle: RecommendedAngle, raw: RawLead, enriched: EnrichedLead, rng: random.Random
) -> str:
    pool: dict[str, list[str]] = {
        "pain_point": [
            f"scaling {raw.company}'s pipeline?",
            f"the {enriched.industry or 'B2B'} pipeline gap",
            "two questions on lead qualification",
        ],
        "social_proof": [
            f"how 3 {enriched.industry or 'SaaS'} teams cut SDR time 60%",
            "what stripe + segment do for outbound",
            f"a quick {enriched.funding_stage or 'startup'} playbook",
        ],
        "curiosity": [
            f"saw your post about {raw.company}",
            "an odd question for you",
            f"{raw.full_name.split()[0]}, 30 seconds?",
        ],
        "value_prop": [
            f"3x qualified pipeline for {raw.company}",
            f"a 30-min idea for {raw.company}'s outbound",
            f"unlocking {raw.company}'s ICP",
        ],
    }
    return rng.choice(pool[angle])


def _hook_sentence(hook: str) -> str:
    """Turn a qualifier hook into a sentence that reads naturally in an email.

    Hooks keep their original casing ("Series A", product names); the old
    templates lowercased them and spliced quotes mid-sentence.
    """
    h = hook.strip()
    if h.startswith("Recently closed "):
        return f"Congrats on the recently closed {h.removeprefix('Recently closed ')}."
    if h.startswith("Posted:"):
        post = h.removeprefix("Posted:").strip().strip('"').rstrip(".!?… ")
        return f'I enjoyed your post "{post}."'
    if h.startswith("Tech stack includes "):
        stack = h.removeprefix("Tech stack includes ")
        return f"Your tech stack ({stack}) looks a lot like our best customers'."
    return h if h.endswith((".", "!", "?")) else f"{h}."


def _mock_body(
    angle: RecommendedAngle,
    first_name: str,
    raw: RawLead,
    enriched: EnrichedLead,
    hook1: str,
    hook2: str,
) -> str:
    company = raw.company
    industry = enriched.industry or "B2B"
    size = f"teams of {enriched.company_size} people" if enriched.company_size else "teams your size"
    fact1 = _hook_sentence(hook1)
    fact2 = f" {_hook_sentence(hook2)}" if hook2 != hook1 else ""
    templates = {
        "pain_point": (
            f"Hi {first_name},\n\n{fact1} {size[0].upper()}{size[1:]} often hit an outbound "
            f"bottleneck around this stage, with reps spending about 6 hours a week qualifying "
            f"leads that never close.{fact2}\n\nWorth a 15-min call next week? I can bring a "
            f"short workup on {company}."
        ),
        "social_proof": (
            f"Hi {first_name},\n\n{fact1} We recently helped a "
            f"{enriched.funding_stage or 'growth-stage'} {industry} team triple its qualified "
            f"pipeline in one quarter, and {company} looks to be at a similar point.{fact2}\n\n"
            f"Open to a 15-min call to see if the same playbook fits?"
        ),
        "curiosity": (
            f"Hi {first_name},\n\n{fact1} We're running a small experiment with three "
            f"{industry} teams on how outbound changes at moments like this, and I think "
            f"you'd find the data interesting.{fact2}\n\nWorth a 15-min call to swap notes? "
            f"No pitch, just curious how you're approaching it at {company}."
        ),
        "value_prop": (
            f"Hi {first_name},\n\nFor {industry} {size} like {company}, we typically lift "
            f"qualified pipeline 30–50% in the first quarter. {fact1}{fact2}\n\n"
            f"If that rings true, would a 15-min call next week make sense?"
        ),
    }
    return templates[angle]
