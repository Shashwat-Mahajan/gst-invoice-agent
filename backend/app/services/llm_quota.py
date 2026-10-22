"""
Groq rate-limit handling for the LLM verification pass.

Two different 429s exist and need different handling:
  * per-minute limits (TPM/RPM): short wait, retry a few times in-process.
  * daily token cap (TPD): waiting minutes is pointless. Fail fast with
    LLMQuotaExhausted so the Celery task can requeue itself, instead of
    finishing the invoice in a degraded, heuristic-only state.
"""

import logging
import re
import time

import groq

logger = logging.getLogger(__name__)

MAX_DEFERRALS = (
    30  # requeues per invoice (30 x 45 min is about 22 h, covers a rolling 24 h window)
)
MAX_COUNTDOWN = 45 * 60  # keep below Redis' default 1 h visibility timeout
MIN_COUNTDOWN = 60
SAFETY_SECONDS = 30
RATE_RETRIES = 4  # in-process retries for per-minute limits and transient errors
RATE_SLEEP_CAP = 60

_RETRY_RE = re.compile(r"try again in\s+((?:\d+(?:\.\d+)?(?:h|ms|m|s))+)", re.I)
_PART_RE = re.compile(r"(\d+(?:\.\d+)?)(h|ms|m|s)", re.I)
_UNIT_SECONDS = {"h": 3600.0, "m": 60.0, "s": 1.0, "ms": 0.001}


class LLMQuotaExhausted(Exception):
    """The daily token/request cap is used up. `countdown` is seconds to wait before retrying."""

    def __init__(self, message: str, countdown: int):
        super().__init__(message)
        self.countdown = countdown


def parse_retry_after_seconds(text: str) -> float | None:
    """'Please try again in 7m12.5s' -> 432.5. None if the message has no hint."""
    m = _RETRY_RE.search(text or "")
    if not m:
        return None
    total = 0.0
    for num, unit in _PART_RE.findall(m.group(1)):
        total += float(num) * _UNIT_SECONDS[unit.lower()]
    return total


def is_daily_quota_error(text: str) -> bool:
    t = (text or "").lower()
    return (
        "tokens per day" in t or "(tpd)" in t or "requests per day" in t or "(rpd)" in t
    )


def countdown_for(text: str) -> int:
    secs = parse_retry_after_seconds(text)
    if secs is None:
        secs = 3600.0
    return int(min(MAX_COUNTDOWN, max(MIN_COUNTDOWN, secs + SAFETY_SECONDS)))


def call_with_quota_guard(client, make_call, sleep=time.sleep):
    """
    make_call(client) performs the API request and returns the response.
    The SDK's own retries are switched off (max_retries=0) so a daily-cap 429
    surfaces immediately instead of burning minutes on pointless retries.
    """
    c = client.with_options(max_retries=0)
    for attempt in range(RATE_RETRIES + 1):
        try:
            return make_call(c)
        except groq.RateLimitError as exc:
            text = str(exc)
            if is_daily_quota_error(text):
                raise LLMQuotaExhausted(text[:500], countdown_for(text)) from exc
            if attempt == RATE_RETRIES:
                raise
            wait = parse_retry_after_seconds(text)
            if wait is None:
                wait = 5 * (attempt + 1)
            logger.warning("Groq per-minute limit, retrying in %.0fs", wait)
            sleep(min(wait, RATE_SLEEP_CAP) + 1)
        except (
            groq.APIConnectionError,
            groq.APITimeoutError,
            groq.InternalServerError,
        ):
            if attempt == RATE_RETRIES:
                raise
            sleep(2**attempt)
