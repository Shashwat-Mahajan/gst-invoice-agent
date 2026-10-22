"""Unpaid-invoice computation shared by the payables view, exception queue and reminders."""

from dataclasses import dataclass
from datetime import date

from app.core.tenancy import TenantContext, scoped_query
from app.models.bank_transaction import BankTransaction
from app.models.invoice import Invoice, InvoiceStatus
from app.services.due_dates import compute_due_date

DUE_SOON_DAYS = 7
BUCKET_ORDER = {"overdue": 0, "due_soon": 1, "upcoming": 2, "unknown": 3}


@dataclass
class UnpaidItem:
    invoice: Invoice
    due_date: date | None
    due_assumed: bool
    days_overdue: int | None  # positive = overdue by N days, negative = due in N days
    bucket: str  # overdue | due_soon | upcoming | unknown


def get_unpaid(
    db, tenant: TenantContext, today: date | None = None
) -> list[UnpaidItem]:
    """Approved/exported invoices with no CONFIRMED bank match."""
    today = today or date.today()
    paid_ids = {
        i
        for (i,) in scoped_query(db, BankTransaction, tenant)
        .with_entities(BankTransaction.matched_invoice_id)
        .filter(BankTransaction.match_status == "confirmed")
        .all()
    }
    invoices = (
        scoped_query(db, Invoice, tenant)
        .filter(Invoice.status.in_([InvoiceStatus.APPROVED, InvoiceStatus.EXPORTED]))
        .all()
    )
    items = []
    for inv in invoices:
        if inv.id in paid_ids:
            continue
        due, assumed = compute_due_date(inv.invoice_date, inv.payment_terms)
        if due is None:
            days, bucket = None, "unknown"
        else:
            days = (today - due).days
            bucket = (
                "overdue"
                if days > 0
                else ("due_soon" if days >= -DUE_SOON_DAYS else "upcoming")
            )
        items.append(UnpaidItem(inv, due, assumed, days, bucket))
    items.sort(
        key=lambda x: (
            BUCKET_ORDER[x.bucket],
            -(x.days_overdue if x.days_overdue is not None else -(10**6)),
        )
    )
    return items
