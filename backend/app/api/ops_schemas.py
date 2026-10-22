from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


# ---- unpaid invoices (overdue-payables view)
class UnpaidInvoiceOut(BaseModel):
    invoice_id: str
    status: str
    supplier_name: str | None = None
    invoice_number: str | None = None
    invoice_date: date | None = None
    payment_terms: str | None = None
    total_amount: Decimal | None = None
    due_date: date | None = None
    due_date_assumed: bool
    days_overdue: int | None = None  # positive = overdue, negative = days until due
    bucket: str  # overdue | due_soon | upcoming | unknown


class UnpaidSummary(BaseModel):
    count: int
    total_outstanding: Decimal
    overdue_count: int
    overdue_amount: Decimal


class UnpaidResponse(BaseModel):
    summary: UnpaidSummary
    items: list[UnpaidInvoiceOut]


# ---- audit log (read-only)
class AuditLogOut(BaseModel):
    id: str
    actor_user_id: str | None = None
    action: str
    entity_type: str
    entity_id: str
    before_state: dict | None = None
    after_state: dict | None = None
    note: str | None = None
    created_at: datetime

    class Config:
        from_attributes = True


# ---- exception queue
class ExceptionOut(BaseModel):
    type: str
    severity: str  # high | medium | low
    entity_type: str  # invoice | bank_transaction
    entity_id: str
    title: str
    detail: str
    occurred_at: datetime | None = None


class ExceptionsResponse(BaseModel):
    total: int
    counts_by_type: dict[str, int]
    counts_by_severity: dict[str, int]
    items: list[ExceptionOut]


# ---- reminders
class ReminderOut(BaseModel):
    id: str
    invoice_id: str
    kind: str
    subject: str
    body: str
    due_date: date | None = None
    due_assumed: bool
    status: str
    decided_by: str | None = None
    decided_at: datetime | None = None
    created_at: datetime

    class Config:
        from_attributes = True


class ReminderGenerateResponse(BaseModel):
    created: int
    skipped_existing: int
    overdue_invoices: int
    due_soon_invoices: int
