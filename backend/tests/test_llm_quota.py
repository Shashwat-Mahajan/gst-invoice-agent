import groq
import httpx
import pytest

from app.services import llm_quota as q

TPD = (
    "Error code: 429 - {'error': {'message': 'Rate limit reached for model `qwen/qwen3.8-27b` "
    "in organization `org_x` service tier `on_demand` on tokens per day (TPD): Limit 200000, "
    "Used 199945, Requested 3340. Please try again in 7m12.5s. Need more tokens?'}}"
)
TPM = (
    "Error code: 429 - {'error': {'message': 'Rate limit reached for model `qwen/qwen3.8-27b` "
    "on tokens per minute (TPM): Limit 8000, Used 7000, Requested 3000. Please try again in 3.5s.'}}"
)


def _rl(msg):
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    return groq.RateLimitError(
        msg, response=httpx.Response(429, request=req), body=None
    )


class _Client:
    def __init__(self, errors):
        self.errors = list(errors)
        self.calls = 0

    def with_options(self, **kw):
        assert kw.get("max_retries") == 0  # SDK retries must be off
        return self


def _make_call(c):
    c.calls += 1
    if c.errors:
        raise c.errors.pop(0)
    return "ok"


def test_parse_retry_after():
    assert q.parse_retry_after_seconds("Please try again in 7m12.5s.") == pytest.approx(
        432.5
    )
    assert q.parse_retry_after_seconds("try again in 1h2m3s") == 3723
    assert q.parse_retry_after_seconds("try again in 105ms") == pytest.approx(0.105)
    assert q.parse_retry_after_seconds("no hint here") is None


def test_daily_vs_minute_detection():
    assert q.is_daily_quota_error(TPD)
    assert not q.is_daily_quota_error(TPM)


def test_countdown_is_clamped():
    assert q.countdown_for("try again in 2s") == q.MIN_COUNTDOWN
    assert q.countdown_for("try again in 9h") == q.MAX_COUNTDOWN
    assert q.countdown_for("no hint") == q.MAX_COUNTDOWN  # no hint: assume 1 h, clamped


def test_daily_cap_fails_fast_with_one_call():
    c = _Client([_rl(TPD)])
    with pytest.raises(q.LLMQuotaExhausted) as e:
        q.call_with_quota_guard(c, _make_call, sleep=lambda s: None)
    assert c.calls == 1
    assert e.value.countdown == int(432.5 + q.SAFETY_SECONDS)


def test_minute_limit_retries_then_succeeds():
    c = _Client([_rl(TPM)])
    slept = []
    assert q.call_with_quota_guard(c, _make_call, sleep=slept.append) == "ok"
    assert c.calls == 2 and len(slept) == 1


def test_minute_limit_gives_up_after_retries():
    c = _Client([_rl(TPM)] * 10)
    with pytest.raises(groq.RateLimitError):
        q.call_with_quota_guard(c, _make_call, sleep=lambda s: None)
    assert c.calls == q.RATE_RETRIES + 1
