import enum

from sqlalchemy import Column, String, Numeric, Date, Enum, JSON, Float, CHAR
from sqlalchemy.orm import relationship

from app.core.db import Base
from app.models.base import UUIDPKMixin, TimestampMixin, OrgScopedMixin


class InvoiceStatus(str, enum.Enum):
    UPLOADED = "uploaded"  # file stored, OCR not yet run
    PROCESSING = "processing"  # OCR/extraction in progress (Celery task running)
    EXTRACTED = "extracted"  # extraction done, awaiting human review
    NEEDS_REVIEW = "needs_review"  # low-confidence fields or validation failures found
    REVIEWED = "reviewed"  # human has corrected/confirmed fields
    APPROVED = "approved"  # accountant approved for export
    EXPORTED = "exported"  # included in a CSV/Tally export
    REJECTED = "rejected"  # discarded by a human (junk/duplicate upload)


class Invoice(Base, UUIDPKMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "invoices"

    # -- source file --
    storage_object_name = Column(String(512), nullable=False)  # MinIO object key
    original_filename = Column(String(255), nullable=False)
    content_type = Column(String(100), nullable=False)

    status = Column(Enum(InvoiceStatus), nullable=False, default=InvoiceStatus.UPLOADED)

    # -- extracted fields (per brief: supplier, GSTIN, invoice #/date, line items,
    #    tax components, totals, payment terms) --
    supplier_name = Column(String(255), nullable=True)
    supplier_gstin = Column(String(15), nullable=True)
    invoice_number = Column(String(100), nullable=True)
    invoice_date = Column(Date, nullable=True)
    payment_terms = Column(String(255), nullable=True)

    # line items stored as JSON for MVP: [{description, qty, unit_price, amount}, ...]
    # normalize into a separate table post-MVP if querying individual line items
    # becomes a real requirement (e.g. HSN-code-level reporting).
    # Populated by the LLM verification pass (app/services/llm_verification.py) --
    # the heuristic OCR pass has no table-parsing logic and never attempts this.
    line_items = Column(JSON, nullable=True)

    # tax components broken out individually -- CGST/SGST/IGST is India-specific
    # and generic invoice-extraction models often get this wrong, so it's
    # tracked as distinct fields rather than folded into a generic "tax" total.
    cgst_amount = Column(Numeric(12, 2), nullable=True)
    sgst_amount = Column(Numeric(12, 2), nullable=True)
    igst_amount = Column(Numeric(12, 2), nullable=True)
    subtotal_amount = Column(Numeric(12, 2), nullable=True)
    total_amount = Column(Numeric(12, 2), nullable=True)

    # -- extraction confidence & validation (Phase 2 accuracy layer) --
    # per-field confidence scores from OCR, e.g. {"supplier_gstin": 0.92, ...}
    field_confidence = Column(JSON, nullable=True)
    gstin_checksum_valid = Column(
        String(20), nullable=True
    )  # "valid" / "invalid" / "not_checked"
    totals_reconciled = Column(
        String(20), nullable=True
    )  # "valid" / "invalid" / "not_checked"

    # -- duplicate detection (Phase 3) --
    # "not_checked" (default, detection hasn't run yet) / "none" (checked,
    # no duplicate found) / "exact" (deterministic match: same org + GSTIN +
    # invoice_number + total_amount) / "near" (ChromaDB similarity match
    # above threshold, not an exact field match -- needs human judgment)
    duplicate_status = Column(String(20), nullable=False, default="not_checked")
    # FK-shaped but not an actual ForeignKey constraint, deliberately --
    # the matched invoice could theoretically be corrected/deleted later
    # and this is an informational pointer for the review UI, not a
    # referential-integrity-critical relationship. Same pattern as
    # AuditLog.entity_id, which also isn't a real FK.
    duplicate_of_invoice_id = Column(CHAR(36), nullable=True)

    # raw OCR output kept for audit/debugging/future retraining, not shown to user
    raw_ocr_output = Column(JSON, nullable=True)
