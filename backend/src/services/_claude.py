"""Internal helpers for talking to Claude.

We centralize three concerns here so each service module stays small:

1. **Concurrency**: a global ``asyncio.Semaphore`` clamps how many in-flight
   requests we allow against the Anthropic API. Real code should respect
   the per-org rate limit, and a semaphore is the simplest correct knob.

2. **Retries**: Anthropic 5xx and overloaded errors are retried with
   exponential backoff via ``tenacity``.

3. **Cost accounting**: every call records token usage to the
   ``usage_events`` table. Operators get a /api/usage endpoint for free.

Tests inject a stub ``AsyncAnthropic`` to avoid real network calls.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from anthropic import APIError, APIStatusError, AsyncAnthropic
from anthropic.types import Message, ToolUseBlock

from src.config import Settings, get_settings
from src.utils.cost import estimate_cost_usd
from src.utils.logging import get_logger
from src.utils.retry import async_retrying

log = get_logger(__name__)

# Module-level semaphore: shared across every Claude call in the process.
_semaphore: asyncio.Semaphore | None = None
# Module-level singleton client so connection pooling actually works.
_client: AsyncAnthropic | None = None


def _get_semaphore(settings: Settings) -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(settings.claude_max_concurrency)
    return _semaphore


def get_client(settings: Settings | None = None) -> AsyncAnthropic:
    """Return the process-wide AsyncAnthropic client."""
    global _client
    settings = settings or get_settings()
    if _client is None:
        _client = AsyncAnthropic(api_key=settings.anthropic_api_key)
    return _client


def set_client(client: AsyncAnthropic) -> None:
    """Override the singleton client — used by tests to inject mocks."""
    global _client
    _client = client


@dataclass(slots=True)
class ClaudeCallResult:
    """Bag of useful things from a single Claude call."""

    content: dict[str, Any]
    raw_text: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    model: str


async def call_with_tool(
    *,
    system: str,
    user_message: str,
    tool_name: str,
    tool_description: str,
    tool_schema: dict[str, Any],
    settings: Settings | None = None,
    max_tokens: int = 1024,
) -> ClaudeCallResult:
    """Invoke Claude in tool-use mode and return the parsed tool input.

    Tool use is the most reliable way to get strict JSON out of Claude
    today — we publish a JSON schema, force the model to pick that tool,
    and pull the structured arguments back out.
    """
    settings = settings or get_settings()
    sem = _get_semaphore(settings)
    client = get_client(settings)

    tool_definition = {
        "name": tool_name,
        "description": tool_description,
        "input_schema": tool_schema,
    }

    async def _invoke() -> Message:
        async with sem:
            # The SDK uses TypedDicts; we build plain dicts for clarity and
            # pass them through. mypy strict can't reconcile the dict literal
            # with the TypedDict overload, so we cast at the call boundary.
            message: Message = await client.messages.create(  # type: ignore[call-overload]
                model=settings.claude_model,
                max_tokens=max_tokens,
                system=system,
                tools=[tool_definition],
                tool_choice={"type": "tool", "name": tool_name},
                messages=[{"role": "user", "content": user_message}],
            )
            return message

    async for attempt in async_retrying(retry_on=(APIError, APIStatusError, TimeoutError)):
        with attempt:
            message = await _invoke()
            return _parse_tool_message(message, tool_name, settings.claude_model)

    raise RuntimeError("unreachable: AsyncRetrying re-raises on exhaustion")


async def call_text(
    *,
    system: str,
    user_message: str,
    settings: Settings | None = None,
    max_tokens: int = 1024,
) -> ClaudeCallResult:
    """Plain text call — no tool use, no JSON. Used for free-form drafting."""
    settings = settings or get_settings()
    sem = _get_semaphore(settings)
    client = get_client(settings)

    async def _invoke() -> Message:
        async with sem:
            message: Message = await client.messages.create(
                model=settings.claude_model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user_message}],
            )
            return message

    async for attempt in async_retrying(retry_on=(APIError, APIStatusError, TimeoutError)):
        with attempt:
            message = await _invoke()
            text = "".join(
                block.text  # type: ignore[union-attr]
                for block in message.content
                if getattr(block, "type", None) == "text"
            )
            usage = message.usage
            cost = estimate_cost_usd(
                settings.claude_model, usage.input_tokens, usage.output_tokens
            )
            return ClaudeCallResult(
                content={"text": text},
                raw_text=text,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cost_usd=cost,
                model=settings.claude_model,
            )

    raise RuntimeError("unreachable")


def _parse_tool_message(message: Message, tool_name: str, model: str) -> ClaudeCallResult:
    """Pluck the tool-use block out of a message and return it parsed."""
    tool_inputs: dict[str, Any] = {}
    raw_text = ""
    for block in message.content:
        if isinstance(block, ToolUseBlock) and block.name == tool_name:
            tool_inputs = dict(block.input or {})
        elif getattr(block, "type", None) == "text":
            raw_text += block.text  # type: ignore[union-attr]
    if not tool_inputs:
        raise RuntimeError(
            f"claude did not return tool input for tool={tool_name!r}; raw={raw_text!r}"
        )
    usage = message.usage
    return ClaudeCallResult(
        content=tool_inputs,
        raw_text=json.dumps(tool_inputs),
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cost_usd=estimate_cost_usd(model, usage.input_tokens, usage.output_tokens),
        model=model,
    )


# ---------------------------------------------------------------------------
# Demo / mock support
# ---------------------------------------------------------------------------
@dataclass(slots=True)
class CampaignContext:
    """Optional context bundle so services can record usage events."""

    campaign_id: UUID | None = None


async def maybe_log_usage(
    db: Any,
    *,
    stage: str,
    campaign_id: UUID | None,
    result: ClaudeCallResult,
) -> None:
    """Best-effort write to ``usage_events``. Silently skips if DB is unset."""
    if db is None:
        return
    try:
        from src.db import repository  # local import: avoid db dep when mocked
        await repository.insert_usage(
            db,
            campaign_id=campaign_id,
            stage=stage,
            model=result.model,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            cost_usd=result.cost_usd,
        )
    except Exception as exc:  # pragma: no cover — logging only
        log.warning("usage.log_failed", error=str(exc))
