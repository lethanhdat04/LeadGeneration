"""Token-cost accounting for Anthropic models.

Pricing values are public list prices (USD per million tokens). Update when
Anthropic publishes new tiers. Cost numbers are *estimates* — we do not
rely on them for billing, only for the operator dashboard.
"""

from __future__ import annotations

# USD per million tokens, as of 2026 list pricing.
_PRICING: dict[str, tuple[float, float]] = {
    # model: (input_per_mtok, output_per_mtok)
    "claude-opus-4-7": (15.00, 75.00),
    "claude-sonnet-4-6": (3.00, 15.00),
    "claude-sonnet-4-5": (3.00, 15.00),
    "claude-haiku-4-5": (1.00, 5.00),
}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Estimate the USD cost for a single Claude call.

    Falls back to Sonnet pricing when we don't recognize the model — cheaper
    to over-report a missing model than silently log $0.00.
    """
    in_rate, out_rate = _PRICING.get(model, _PRICING["claude-sonnet-4-5"])
    return (input_tokens / 1_000_000) * in_rate + (output_tokens / 1_000_000) * out_rate
