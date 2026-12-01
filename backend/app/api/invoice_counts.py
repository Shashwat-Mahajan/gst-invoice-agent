from fastapi import APIRouter, Depends
from sqlalchemy import func

from app.core.auth import get_current_tenant
from app.core.db import get_db
from app.core.tenancy import TenantContext, scoped_query
from app.models.invoice import Invoice, InvoiceStatus

counts_router = APIRouter(prefix="/invoices", tags=["invoices"])


@counts_router.get("/counts")
def invoice_counts(
    tenant: TenantContext = Depends(get_current_tenant),
    db=Depends(get_db),
):
    """Number of invoices per status for the caller's organization."""
    rows = (
        scoped_query(db, Invoice, tenant)
        .with_entities(Invoice.status, func.count(Invoice.id))
        .group_by(Invoice.status)
        .all()
    )
    out = {s.value: 0 for s in InvoiceStatus}
    for st, n in rows:
        out[st.value if hasattr(st, "value") else str(st).lower()] = n
    return out
