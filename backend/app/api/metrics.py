"""
GET /metrics/corrections -- how often reviewers had to fix the pipeline.

Owner/accountant only, scoped to the caller's organization. All counting
logic is in services/correction_metrics.py (pure, unit-tested); this route
only loads the rows.
"""

from datetime import date

from fastapi import APIRouter, Depends, Query

from app.core.auth import require_role
from app.core.db import get_db
from app.core.tenancy import TenantContext
from app.models.audit import AuditLog
from app.models.invoice_correction import InvoiceCorrection
from app.services.correction_metrics import compute_correction_metrics

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/corrections")
def correction_metrics(
    date_from: date | None = Query(None, description="Inclusive, UTC date"),
    date_to: date | None = Query(None, description="Inclusive, UTC date"),
    tenant: TenantContext = Depends(require_role("owner", "accountant")),
    db=Depends(get_db),
):
    """Per-field correction rates plus the split by where the invoice came from
    (needs_review vs extracted). A correction on an invoice that auto-landed in
    'extracted' means the pipeline was wrong without flagging it.

    Corrections are only captured from the day the invoice_corrections table
    existed; older reviewed invoices are reported as excluded, not guessed at.
    """
    org = tenant.organization_id

    corrections = [
        {
            "invoice_id": c.invoice_id,
            "field": c.field,
            "invoice_status_before": c.invoice_status_before,
            "created_at": c.created_at,
        }
        for c in db.query(InvoiceCorrection)
        .filter(InvoiceCorrection.organization_id == org)
        .all()
    ]
    approvals = [
        {
            "invoice_id": a.entity_id,
            "status_before": (a.before_state or {}).get("status"),
            "created_at": a.created_at,
        }
        for a in db.query(AuditLog)
        .filter(AuditLog.organization_id == org, AuditLog.action == "invoice.approved")
        .all()
    ]
    return compute_correction_metrics(
        corrections, approvals, date_from=date_from, date_to=date_to
    )
