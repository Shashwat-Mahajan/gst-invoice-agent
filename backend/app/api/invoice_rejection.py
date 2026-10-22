from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.audit import write_audit_log
from app.core.auth import require_role
from app.core.db import get_db
from app.core.tenancy import TenantContext, scoped_query
from app.models.invoice import Invoice, InvoiceStatus

rejection_router = APIRouter(prefix="/invoices", tags=["invoices"])

REJECTABLE = (
    InvoiceStatus.EXTRACTED,
    InvoiceStatus.NEEDS_REVIEW,
    InvoiceStatus.REVIEWED,
)


class RejectRequest(BaseModel):
    invoice_ids: list[str] = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=3, max_length=500)


class SkippedInvoice(BaseModel):
    invoice_id: str
    why: str


class RejectResponse(BaseModel):
    rejected: list[str]
    skipped: list[SkippedInvoice]


@rejection_router.post("/reject", response_model=RejectResponse)
def reject_invoices(
    body: RejectRequest,
    tenant: TenantContext = Depends(require_role("owner", "accountant")),
    db=Depends(get_db),
):
    """Discard junk/duplicate uploads so they leave the review queue and exception list.
    Only invoices not yet approved (extracted / needs_review / reviewed) can be rejected.
    The reason is stored in the audit log. Rejected invoices cannot be approved or exported.
    """
    ids = list(dict.fromkeys(body.invoice_ids))
    found = {
        i.id: i
        for i in scoped_query(db, Invoice, tenant).filter(Invoice.id.in_(ids)).all()
    }
    rejected, skipped = [], []
    for iid in ids:
        inv = found.get(iid)
        if inv is None:
            skipped.append(SkippedInvoice(invoice_id=iid, why="not found"))
        elif inv.status not in REJECTABLE:
            skipped.append(
                SkippedInvoice(
                    invoice_id=iid,
                    why=f"status is '{inv.status.value}'; only extracted, needs_review or reviewed can be rejected",
                )
            )
        else:
            before = inv.status.value
            inv.status = InvoiceStatus.REJECTED
            write_audit_log(
                db,
                organization_id=tenant.organization_id,
                actor_user_id=tenant.user_id,
                action="invoice.rejected",
                entity_type="invoice",
                entity_id=inv.id,
                before_state={"status": before},
                after_state={"status": "rejected"},
                note=body.reason,
            )
            rejected.append(iid)
    if not rejected:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={
                "message": "No invoices were rejected.",
                "skipped": [s.model_dump() for s in skipped],
            },
        )
    db.commit()
    return RejectResponse(rejected=rejected, skipped=skipped)
