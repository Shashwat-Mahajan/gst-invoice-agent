from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.ops_schemas import UnpaidInvoiceOut, UnpaidResponse, UnpaidSummary
from app.core.auth import get_current_tenant
from app.core.db import get_db
from app.core.tenancy import TenantContext
from app.services.payables import BUCKET_ORDER, get_unpaid

# Same prefix as the reconciliation router; paths don't collide.
payables_router = APIRouter(prefix="/reconciliation", tags=["reconciliation"])


@payables_router.get("/unpaid-invoices", response_model=UnpaidResponse)
def unpaid_invoices(
    bucket: str | None = Query(
        None, description="Comma-separated: overdue,due_soon,upcoming,unknown"
    ),
    tenant: TenantContext = Depends(get_current_tenant),
    db=Depends(get_db),
):
    """Approved/exported invoices with no confirmed bank payment, most overdue first.
    Due date = invoice_date + parsed payment terms (assumed 30 days if terms unclear;
    see due_date_assumed)."""
    items = get_unpaid(db, tenant)
    summary_items = (
        items  # summary always covers everything, filter only trims the list
    )
    if bucket:
        wanted = [b.strip() for b in bucket.split(",") if b.strip()]
        bad = [b for b in wanted if b not in BUCKET_ORDER]
        if bad:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Invalid bucket value(s): {bad}. Valid: {sorted(BUCKET_ORDER)}.",
            )
        items = [i for i in items if i.bucket in wanted]

    def amt(i):
        return i.invoice.total_amount or Decimal("0")

    overdue = [i for i in summary_items if i.bucket == "overdue"]
    return UnpaidResponse(
        summary=UnpaidSummary(
            count=len(summary_items),
            total_outstanding=sum((amt(i) for i in summary_items), Decimal("0")),
            overdue_count=len(overdue),
            overdue_amount=sum((amt(i) for i in overdue), Decimal("0")),
        ),
        items=[
            UnpaidInvoiceOut(
                invoice_id=i.invoice.id,
                status=i.invoice.status.value,
                supplier_name=i.invoice.supplier_name,
                invoice_number=i.invoice.invoice_number,
                invoice_date=i.invoice.invoice_date,
                payment_terms=i.invoice.payment_terms,
                total_amount=i.invoice.total_amount,
                due_date=i.due_date,
                due_date_assumed=i.due_assumed,
                days_overdue=i.days_overdue,
                bucket=i.bucket,
            )
            for i in items
        ],
    )
