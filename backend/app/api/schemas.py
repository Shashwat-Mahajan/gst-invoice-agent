from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


class LineItem(BaseModel):
    description: str
    quantity: float | None = None
    unit_price: Decimal | None = None
    amount: Decimal | None = None
    hsn_code: str | None = None


class InvoiceUploadResponse(BaseModel):
    id: str
    original_filename: str
    status: str
    message: str


class InvoiceDetail(BaseModel):
    id: str
    status: str
    original_filename: str

    supplier_name: str | None = None
    supplier_gstin: str | None = None
    invoice_number: str | None = None
    invoice_date: date | None = None
    payment_terms: str | None = None

    line_items: list[LineItem] | None = None

    cgst_amount: Decimal | None = None
    sgst_amount: Decimal | None = None
    igst_amount: Decimal | None = None
    subtotal_amount: Decimal | None = None
    total_amount: Decimal | None = None

    field_confidence: dict | None = None
    gstin_checksum_valid: str | None = None
    totals_reconciled: str | None = None

    # Duplicate detection (Phase 3). duplicate_status defaults to
    # "not_checked" at the DB level (NOT NULL), so this will never
    # actually be None for an invoice that's gone through extraction --
    # it's only Optional here because older rows from before this field
    # existed, or an invoice still mid-PROCESSING, could in principle
    # not have run detection yet.
    duplicate_status: str | None = None
    duplicate_of_invoice_id: str | None = None

    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class InvoiceFieldCorrection(BaseModel):
    """Human corrections submitted from the review UI. Only include fields
    that were actually changed -- this becomes the audit log's before/after
    diff and, later, the fine-tuning feedback signal."""

    supplier_name: str | None = None
    supplier_gstin: str | None = None
    invoice_number: str | None = None
    invoice_date: date | None = None
    payment_terms: str | None = None
    line_items: list[LineItem] | None = None
    cgst_amount: Decimal | None = None
    sgst_amount: Decimal | None = None
    igst_amount: Decimal | None = None
    subtotal_amount: Decimal | None = None
    total_amount: Decimal | None = None
