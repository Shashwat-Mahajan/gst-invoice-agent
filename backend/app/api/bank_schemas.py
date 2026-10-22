from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


class BankTxnOut(BaseModel):
    id: str
    txn_date: date
    narration: str
    reference: str | None = None
    debit: Decimal
    credit: Decimal
    balance: Decimal | None = None
    match_status: str
    matched_invoice_id: str | None = None
    match_score: Decimal | None = None
    match_kind: str | None = None
    match_reasons: list[str] | None = None
    created_at: datetime

    class Config:
        from_attributes = True


class BankUploadResponse(BaseModel):
    upload_batch_id: str
    rows_parsed: int
    inserted: int
    skipped_already_uploaded: int
    warnings: list[str]


class InvoiceSummary(BaseModel):
    id: str
    supplier_name: str | None = None
    invoice_number: str | None = None
    invoice_date: date | None = None
    total_amount: Decimal | None = None
    status: str


class SuggestionOut(BaseModel):
    transaction: BankTxnOut
    invoice: InvoiceSummary | None = None
    band: str  # "suggested" (>=0.70) | "possible"


class ReconRunResponse(BaseModel):
    transactions_considered: int
    invoices_considered: int
    suggested: int
    possible: int


class ConfirmRequest(BaseModel):
    # Omit to accept the system's suggestion; provide for a manual match.
    invoice_id: str | None = None
    # Required when invoice_id differs from the system's current suggestion for this payment.
    override: bool = False
    note: str | None = None
