from datetime import datetime, timedelta

from app.services.reprocess_rules import (
    is_stuck,
    quota_deferred,
    single_reprocess_block_reason,
)

NOW = datetime(2026, 10, 18, 12, 0, 0)


def ago(minutes):
    return NOW - timedelta(minutes=minutes)


def test_quota_deferred_marker():
    assert quota_deferred({"quota_deferred": {"attempt": 1}})
    assert not quota_deferred({"verification_error": "x"})
    assert not quota_deferred(None)


def test_is_stuck_only_for_uploaded_or_processing_and_old_enough():
    assert is_stuck("processing", ago(60), NOW, 30)
    assert is_stuck("uploaded", ago(60), NOW, 30)
    assert not is_stuck("processing", ago(10), NOW, 30)
    assert not is_stuck("needs_review", ago(600), NOW, 30)
    assert not is_stuck("processing", None, NOW, 30)


def test_single_allows_orphan_and_degraded_review():
    assert single_reprocess_block_reason("processing", ago(60), None, NOW) is None
    assert single_reprocess_block_reason("uploaded", ago(60), None, NOW) is None
    assert (
        single_reprocess_block_reason(
            "needs_review", ago(1), {"quota_exhausted": True}, NOW
        )
        is None
    )


def test_single_refuses_human_work_and_finished_states():
    for s in ("reviewed", "approved", "exported", "rejected", "extracted"):
        assert single_reprocess_block_reason(s, ago(600), None, NOW)


def test_single_refuses_quota_deferred_and_fresh_processing():
    # CHANGED: a real marker always carries retry_in_seconds, and a deferral only
    # blocks while its retry is still pending (wait + 10 min grace = 16 min here).
    # The old fixture (no retry_in_seconds, 600 minutes old) is now correctly
    # treated as overdue and reprocessable; that case is tested in
    # test_reprocess_rules_extra.py.
    fresh_qd = {"quota_deferred": {"attempt": 2, "retry_in_seconds": 360}}
    assert "quota" in single_reprocess_block_reason("processing", ago(8), fresh_qd, NOW)
    assert "processing window" in single_reprocess_block_reason(
        "processing", ago(2), None, NOW
    )
