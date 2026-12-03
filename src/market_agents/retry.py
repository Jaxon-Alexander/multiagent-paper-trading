"""Bounded retries for *transient* Gemini service errors (not 429 quota errors).

Only the MODEL request is retried. A returned but invalid JSON/contract response
is a validation failure and must not be treated as a 503 or retried.

Three attempts TOTAL: first call + up to two retries, with 1s and 2s backoff.
The separate Streamlit worker still enforces its overall timeout and cancellation.
"""
from __future__ import annotations

import re
import time
from typing import Callable, TypeVar

T = TypeVar("T")
MAX_GEMINI_ATTEMPTS = 3
_RETRYABLE_CODES = frozenset((502, 503, 504))


def transient_gemini_error(exc: Exception) -> bool:
    """Return True only for high-demand / transient gateway failures.

    Use structured SDK codes when present. News provider's HTTP wrapper also
    preserves the numeric status; text fallback covers older SDK exceptions.
    Quota exhaustion (429) and authentication/invalid request errors fail fast.
    """
    code = getattr(exc, "code", None)
    if code is None:
        code = getattr(exc, "status_code", None)
    if code is not None:
        try:
            return int(code) in _RETRYABLE_CODES
        except (ValueError, TypeError):
            return False
    message = str(exc)
    if re.search(r"\b(?:429|401|403|400|404)\b", message) or "RESOURCE_EXHAUSTED" in message.upper():
        return False
    return bool(re.search(r"\b(?:502|503|504)\b", message)
                or re.search(r"\b(?:UNAVAILABLE|BAD GATEWAY|HIGH DEMAND)\b", message, flags=re.I))


def call_with_gemini_retries(
    operation: Callable[[], T], *,
    on_failure: Callable[[int, bool, Exception, float], None] | None = None,
    sleep: Callable[[float], None] | None = None,
) -> T:
    """Invoke a Gemini endpoint at most 3 times for 502/503/504 failures.

    on_failure is emitted on each failed attempt and can update the UI trace.
    No automatic retry of malformed model output, quota errors, or broker calls.
    """
    sleep = sleep or time.sleep
    for attempt in range(1, MAX_GEMINI_ATTEMPTS + 1):
        try:
            return operation()
        except Exception as exc:
            retry = attempt < MAX_GEMINI_ATTEMPTS and transient_gemini_error(exc)
            delay = float(2 ** (attempt - 1)) if retry else 0.0
            if on_failure is not None:
                on_failure(attempt, retry, exc, delay)
            if not retry:
                raise
            sleep(delay)
    raise AssertionError("Unreachable: retry loop must return or raise")
