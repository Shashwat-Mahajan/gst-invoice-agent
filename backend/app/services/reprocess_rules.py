"""
Pure rules for re-queueing invoices whose extraction task never finished.
No DB / FastAPI imports so they are trivially unit-testable.
"""

from datetime import datetime, timedelta

MIN_RUNNING_MINUTES = 5  # a task younger than this may genuinely still be running
STUCK_STATUSES = ("uploaded", "processing")
SINGLE_STATUSES = ("uploaded", "processing", "needs_review")

# NEW: statuses in which an extraction task delivery is still valid
RUNNABLE_STATUSES = ("uploaded", "processing")
# NEW: extra wait beyond a quota retry's own countdown before we call it lost
QUOTA_GRACE_MINUTES = 10


def _val(status) -> str:
    return getattr(status, "value", status)


def quota_deferred(raw_ocr_output) -> bool:
    """True when the task parked itself waiting for Groq's daily quota (a retry is already scheduled)."""
    return isinstance(raw_ocr_output, dict) and bool(
        raw_ocr_output.get("quota_deferred")
    )


# NEW
def quota_deferred_overdue(raw_ocr_output, updated_at, now: datetime) -> bool:
    """
    True when a quota retry should have fired long ago (a worker restart or crash
    can leave the message stuck in Redis' unacked set for up to an hour). Such an
    invoice is treated as stuck instead of "retry already scheduled".
    """
    qd = (
        raw_ocr_output.get("quota_deferred")
        if isinstance(raw_ocr_output, dict)
        else None
    )
    if not qd or updated_at is None:
        return False
    wait = int(qd.get("retry_in_seconds") or 0)
    return updated_at < now - timedelta(seconds=wait, minutes=QUOTA_GRACE_MINUTES)


# NEW
def extraction_may_run(status) -> bool:
    """A delivered extraction task may only run while the invoice is still waiting for extraction."""
    return _val(status) in RUNNABLE_STATUSES


def is_stuck(status, updated_at, now: datetime, older_than_minutes: int) -> bool:
    return (
        _val(status) in STUCK_STATUSES
        and updated_at is not None
        and updated_at < now - timedelta(minutes=older_than_minutes)
    )


def single_reprocess_block_reason(status, updated_at, raw_ocr_output, now: datetime):
    """None if the invoice may be re-queued, else a human-readable reason."""
    s = _val(status)
    if s not in SINGLE_STATUSES:
        return (
            f"status is '{s}'; only uploaded, processing or needs_review "
            "invoices can be reprocessed (reviewed/approved ones hold human work)"
        )
    # CHANGED: an overdue quota deferral no longer blocks reprocessing
    if quota_deferred(raw_ocr_output) and not quota_deferred_overdue(
        raw_ocr_output, updated_at, now
    ):
        return "waiting on LLM quota; a retry is already scheduled"
    if s in STUCK_STATUSES and not is_stuck(
        status, updated_at, now, MIN_RUNNING_MINUTES
    ):
        return f"still within the normal processing window (under {MIN_RUNNING_MINUTES} minutes); wait and retry"
    return None
