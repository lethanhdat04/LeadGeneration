"""Retry helpers — exponential backoff with jitter for external APIs.

We standardize retry behavior in one place so service modules don't each
roll their own. `tenacity` handles the heavy lifting; this module just
expresses our defaults.
"""

from __future__ import annotations

from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

DEFAULT_MAX_ATTEMPTS = 4
DEFAULT_BASE_SECONDS = 1.0
DEFAULT_MAX_SECONDS = 30.0


def async_retrying(
    *,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    base: float = DEFAULT_BASE_SECONDS,
    max_wait: float = DEFAULT_MAX_SECONDS,
    retry_on: tuple[type[BaseException], ...] = (Exception,),
) -> AsyncRetrying:
    """Build an ``AsyncRetrying`` with our standard backoff policy."""
    return AsyncRetrying(
        stop=stop_after_attempt(max_attempts),
        wait=wait_exponential_jitter(initial=base, max=max_wait),
        retry=retry_if_exception_type(retry_on),
        reraise=True,
    )
