from datetime import datetime, timedelta

from app.services.reprocess_rules import (
    extraction_may_run,
    quota_deferred_overdue,
    single_reprocess_block_reason,
)

NOW = datetime(2026, 10, 19, 15, 0, 0)
QD = {"quota_deferred": {"retry_in_seconds": 360}}


def test_extraction_may_run_only_while_waiting():
    assert extraction_may_run("uploaded")
    assert extraction_may_run("processing")
    for s in (
        "needs_review",
        "extracted",
        "reviewed",
        "approved",
        "exported",
        "rejected",
    ):
        assert not extraction_may_run(s)


def test_quota_overdue_window_is_wait_plus_ten_minutes():
    # 360 s wait + 10 min grace = 16 min
    assert not quota_deferred_overdue(QD, NOW - timedelta(minutes=15), NOW)
    assert quota_deferred_overdue(QD, NOW - timedelta(minutes=17), NOW)


def test_quota_overdue_false_without_marker_or_timestamp():
    assert not quota_deferred_overdue({}, NOW - timedelta(hours=5), NOW)
    assert not quota_deferred_overdue(None, NOW - timedelta(hours=5), NOW)
    assert not quota_deferred_overdue(QD, None, NOW)


def test_fresh_deferral_still_blocks_reprocess():
    reason = single_reprocess_block_reason(
        "processing", NOW - timedelta(minutes=8), QD, NOW
    )
    assert reason is not None and "quota" in reason


def test_overdue_deferral_can_be_reprocessed():
    assert (
        single_reprocess_block_reason(
            "processing", NOW - timedelta(minutes=17), QD, NOW
        )
        is None
    )


def test_reviewed_invoice_is_never_reprocessable():
    assert (
        single_reprocess_block_reason("reviewed", NOW - timedelta(days=1), None, NOW)
        is not None
    )
