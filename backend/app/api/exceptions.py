from collections import Counter
from datetime import datetime, time

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.ops_schemas import ExceptionOut, ExceptionsResponse
from app.core.auth import get_current_tenant
from app.core.db import get_db
from app.core.tenancy import TenantContext, scoped_query
from app.models.bank_transaction import BankTransaction
from app.models.invoice import Invoice, InvoiceStatus
from app.services.payables import get_unpaid
from app.services.reminder_text import format_inr

exceptions_router = APIRouter(prefix="/exceptions", tags=["exceptions"])

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
TYPES = {
    "gstin_invalid",
    "totals_mismatch",
    "duplicate_exact",
    "duplicate_near",
    "needs_review",
    "invoice_overdue",
    "match_pending_review",
    "unmatched_payment",
}
OPEN_INVOICE_STATUSES = [
    InvoiceStatus.EXTRACTED,
    InvoiceStatus.NEEDS_REVIEW,
    InvoiceStatus.REVIEWED,
]


def _name(inv: Invoice) -> str:
    return f"{inv.supplier_name or 'Unknown supplier'} / {inv.invoice_number or inv.original_filename}"


@exceptions_router.get("", response_model=ExceptionsResponse)
def list_exceptions(
    type: str | None = Query(None, description=f"Comma-separated: {sorted(TYPES)}"),
    severity: str | None = Query(None, description="Comma-separated: high,medium,low"),
    limit: int = Query(200, ge=1, le=1000),
    tenant: TenantContext = Depends(get_current_tenant),
    db=Depends(get_db),
):
    """One read-only worklist derived live from invoices, bank transactions and payables.
    There is no 'resolve' action: an exception disappears when its cause is fixed
    (correct the invoice, approve it, confirm the bank match, record the payment)."""
    want_types = {t.strip() for t in type.split(",") if t.strip()} if type else None
    want_sev = (
        {s.strip() for s in severity.split(",") if s.strip()} if severity else None
    )
    if want_types and (bad := want_types - TYPES):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Invalid type(s): {sorted(bad)}. Valid: {sorted(TYPES)}.",
        )
    if want_sev and (bad := want_sev - set(SEVERITY_ORDER)):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"Invalid severity: {sorted(bad)}."
        )

    out: list[ExceptionOut] = []

    def add(t, sev, etype, eid, title, detail, when):
        out.append(
            ExceptionOut(
                type=t,
                severity=sev,
                entity_type=etype,
                entity_id=eid,
                title=title,
                detail=detail,
                occurred_at=when,
            )
        )

    # -- invoices still awaiting sign-off
    for inv in (
        scoped_query(db, Invoice, tenant)
        .filter(Invoice.status.in_(OPEN_INVOICE_STATUSES))
        .all()
    ):
        if inv.gstin_checksum_valid == "invalid":
            add(
                "gstin_invalid",
                "high",
                "invoice",
                inv.id,
                _name(inv),
                "Supplier GSTIN fails checksum validation. Correct it via PATCH /invoices/{id}; approval is blocked until then.",
                inv.updated_at,
            )
        if inv.totals_reconciled == "invalid":
            add(
                "totals_mismatch",
                "high",
                "invoice",
                inv.id,
                _name(inv),
                "Subtotal + taxes does not equal the total. Correct the amounts; approval is blocked until then.",
                inv.updated_at,
            )
        if inv.duplicate_status == "exact":
            add(
                "duplicate_exact",
                "high",
                "invoice",
                inv.id,
                _name(inv),
                f"Exact duplicate of invoice {inv.duplicate_of_invoice_id}.",
                inv.updated_at,
            )
        elif inv.duplicate_status == "near":
            add(
                "duplicate_near",
                "medium",
                "invoice",
                inv.id,
                _name(inv),
                f"Possible duplicate of invoice {inv.duplicate_of_invoice_id}; needs human judgment.",
                inv.updated_at,
            )
        if inv.status == InvoiceStatus.NEEDS_REVIEW:
            add(
                "needs_review",
                "medium",
                "invoice",
                inv.id,
                _name(inv),
                "Low-confidence fields or validation failures found during extraction.",
                inv.updated_at,
            )

    # -- overdue payables
    for u in get_unpaid(db, tenant):
        if u.bucket == "overdue":
            sev = "high" if u.days_overdue > 14 else "medium"
            suffix = " (due date assumed from default terms)" if u.due_assumed else ""
            add(
                "invoice_overdue",
                sev,
                "invoice",
                u.invoice.id,
                _name(u.invoice),
                f"{format_inr(u.invoice.total_amount)} overdue by {u.days_overdue} day(s){suffix}; no confirmed bank payment.",
                datetime.combine(u.due_date, time.min),
            )

    # -- bank side
    for t in (
        scoped_query(db, BankTransaction, tenant)
        .filter(BankTransaction.match_status == "suggested")
        .all()
    ):
        add(
            "match_pending_review",
            "medium",
            "bank_transaction",
            t.id,
            f"{t.txn_date} {t.narration[:60]}",
            f"Suggested match to invoice {t.matched_invoice_id} (score {t.match_score}) awaits confirm/reject.",
            t.created_at,
        )
    for t in (
        scoped_query(db, BankTransaction, tenant)
        .filter(BankTransaction.match_status == "unmatched", BankTransaction.debit > 0)
        .all()
    ):
        add(
            "unmatched_payment",
            "low",
            "bank_transaction",
            t.id,
            f"{t.txn_date} {t.narration[:60]}",
            f"Payment of {format_inr(t.debit)} has no matching invoice. May be a non-invoice expense.",
            t.created_at,
        )

    if want_types:
        out = [e for e in out if e.type in want_types]
    if want_sev:
        out = [e for e in out if e.severity in want_sev]
    out.sort(
        key=lambda e: (
            SEVERITY_ORDER[e.severity],
            -(e.occurred_at.timestamp() if e.occurred_at else 0),
        )
    )

    return ExceptionsResponse(
        total=len(out),
        counts_by_type=dict(Counter(e.type for e in out)),
        counts_by_severity=dict(Counter(e.severity for e in out)),
        items=out[:limit],
    )
