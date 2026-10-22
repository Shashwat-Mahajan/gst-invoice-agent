from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.audit import write_audit_log
from app.core.auth import require_role
from app.core.celery_app import celery_app
from app.core.db import get_db
from app.core.tenancy import TenantContext, scoped_query
from app.models.invoice import Invoice, InvoiceStatus
from app.services.reprocess_rules import (
    STUCK_STATUSES,
    is_stuck,
    quota_deferred,
    quota_deferred_overdue,  # NEW
    single_reprocess_block_reason,
)

reprocess_router = APIRouter(prefix="/invoices", tags=["invoices"])

TASK_NAME = (
    "extract_invoice_fields"  # sent by name so this API never imports the OCR stack
)


class StuckRequest(BaseModel):
    older_than_minutes: int = Field(default=30, ge=5, le=10080)
    limit: int = Field(default=100, ge=1, le=500)
    dry_run: bool = False


class Skipped(BaseModel):
    invoice_id: str
    why: str


class ReprocessResponse(BaseModel):
    requeued: list[str]
    skipped: list[Skipped]
    dry_run: bool = False


def _requeue(db, tenant: TenantContext, inv: Invoice, note: str) -> None:
    """Reset to 'uploaded' (and touch updated_at) so a second call within the window
    cannot queue the same invoice twice. Caller commits, THEN dispatches."""
    before = inv.status.value
    inv.status = InvoiceStatus.UPLOADED
    inv.updated_at = datetime.utcnow()
    # NEW: drop a stale quota-deferral marker. The invoice is no longer waiting on a
    # retry (that retry was lost or is being replaced), and leaving the marker would
    # make the single-invoice endpoint refuse it as "waiting on LLM quota". A new dict
    # is assigned so SQLAlchemy sees the JSON column change.
    if isinstance(inv.raw_ocr_output, dict) and "quota_deferred" in inv.raw_ocr_output:
        inv.raw_ocr_output = {
            k: v for k, v in inv.raw_ocr_output.items() if k != "quota_deferred"
        }
    write_audit_log(
        db,
        organization_id=tenant.organization_id,
        actor_user_id=tenant.user_id,
        action="invoice.reprocess_requested",
        entity_type="invoice",
        entity_id=inv.id,
        before_state={"status": before},
        after_state={"status": "uploaded"},
        note=note,
    )


def _dispatch(invoice_id: str) -> None:
    celery_app.send_task(TASK_NAME, args=[invoice_id])


@reprocess_router.post("/reprocess-stuck", response_model=ReprocessResponse)
def reprocess_stuck(
    body: StuckRequest = StuckRequest(),
    tenant: TenantContext = Depends(require_role("owner", "accountant")),
    db=Depends(get_db),
):
    """Re-queue invoices left in 'uploaded'/'processing' longer than `older_than_minutes`
    (tasks killed by a worker crash). Invoices waiting on LLM quota are skipped on purpose,
    unless their retry is overdue (a lost message after a worker restart).
    Use dry_run=true to see what would be queued."""
    now = datetime.utcnow()
    candidates = (
        scoped_query(db, Invoice, tenant)
        .filter(Invoice.status.in_([InvoiceStatus.UPLOADED, InvoiceStatus.PROCESSING]))
        .order_by(Invoice.created_at)
        .limit(body.limit)
        .all()
    )
    to_queue, skipped = [], []
    for inv in candidates:
        # CHANGED: an overdue quota deferral is treated as stuck, not as "retry scheduled"
        if quota_deferred(inv.raw_ocr_output) and not quota_deferred_overdue(
            inv.raw_ocr_output, inv.updated_at, now
        ):
            skipped.append(
                Skipped(
                    invoice_id=inv.id,
                    why="waiting on LLM quota; retry already scheduled",
                )
            )
        elif not is_stuck(inv.status, inv.updated_at, now, body.older_than_minutes):
            skipped.append(
                Skipped(
                    invoice_id=inv.id,
                    why=f"updated less than {body.older_than_minutes} minutes ago",
                )
            )
        else:
            to_queue.append(inv)

    if body.dry_run:
        return ReprocessResponse(
            requeued=[i.id for i in to_queue], skipped=skipped, dry_run=True
        )

    for inv in to_queue:
        _requeue(
            db, tenant, inv, f"bulk reprocess: stuck > {body.older_than_minutes} min"
        )
    db.commit()

    requeued = []
    for inv in to_queue:
        try:
            _dispatch(inv.id)
            requeued.append(inv.id)
        except (
            Exception
        ) as exc:  # queue down: row stays 'uploaded' and can be re-run later
            skipped.append(
                Skipped(
                    invoice_id=inv.id, why=f"queue unavailable: {type(exc).__name__}"
                )
            )
    return ReprocessResponse(requeued=requeued, skipped=skipped)


@reprocess_router.post("/{invoice_id}/reprocess", response_model=ReprocessResponse)
def reprocess_invoice(
    invoice_id: str,
    tenant: TenantContext = Depends(require_role("owner", "accountant")),
    db=Depends(get_db),
):
    """Re-run extraction for one invoice that is stuck, never started, or finished degraded
    (needs_review). Reviewed, approved, exported and rejected invoices are refused."""
    inv = scoped_query(db, Invoice, tenant).filter(Invoice.id == invoice_id).first()
    if inv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="invoice not found")
    reason = single_reprocess_block_reason(
        inv.status, inv.updated_at, inv.raw_ocr_output, datetime.utcnow()
    )
    if reason:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=reason)

    _requeue(db, tenant, inv, "manual reprocess")
    db.commit()
    try:
        _dispatch(inv.id)
    except Exception as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"queue unavailable ({type(exc).__name__}); invoice is 'uploaded', try again shortly",
        )
    return ReprocessResponse(requeued=[inv.id], skipped=[])
