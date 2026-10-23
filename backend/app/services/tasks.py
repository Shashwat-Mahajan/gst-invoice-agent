import logging
from datetime import datetime

from celery.exceptions import Retry

from app.core.celery_app import celery_app
from app.core.config import settings
from app.core.db import SessionLocal
from app.core.storage import download_file
from app.models import (
    Invoice,
    InvoiceStatus,
)  # noqa: registers all models, see app/models/__init__.py
from app.services.duplicate_detection import detect_duplicates
from app.services.grounding import is_grounded
from app.services.field_sanitizing import (
    clean_text_field,
    normalize_gstin,
    safe_decimal,
)
from app.services.llm_quota import LLMQuotaExhausted, MAX_DEFERRALS
from app.services.llm_verification import verify_fields
from app.services.ocr_extraction import run_ocr
from app.services.reprocess_rules import extraction_may_run
from app.services.validation import (
    validate_gstin_checksum,
    validate_totals_reconciliation,
)

logger = logging.getLogger(__name__)

# fields the verification pass is allowed to check -- deliberately includes
# fields the heuristic extractor never attempts at all (supplier_name,
# invoice_date, payment_terms, line_items) alongside ones it attempts but
# often gets low-confidence on.
#
# line_items specifically: the heuristic extractor (ocr_extraction.py) has
# NO table-parsing logic at all -- it's a key-value regex extractor, not a
# table extractor. So line_items is never in field_confidence after pass 1,
# which means it always qualifies for "needs verification" below and is
# always sent to the LLM pass. This was previously missing from this list
# entirely, which is why line_items was always None regardless of whether
# the invoice actually had a line-item table.
ALL_VERIFIABLE_FIELDS = [
    "supplier_gstin",
    "supplier_name",
    "invoice_number",
    "invoice_date",
    "total_amount",
    "subtotal_amount",
    "cgst_amount",
    "sgst_amount",
    "igst_amount",
    "payment_terms",
    "line_items",
]

MONEY_FIELDS = {
    "total_amount",
    "subtotal_amount",
    "cgst_amount",
    "sgst_amount",
    "igst_amount",
}
DATE_FIELDS = {"invoice_date"}
LIST_FIELDS = {"line_items"}
# string columns with a length limit: values are cleaned/truncated before they reach the DB
TEXT_FIELDS = {"supplier_gstin", "invoice_number", "supplier_name", "payment_terms"}
# an invoice missing any of these after both passes is never auto-accepted
CORE_FIELDS = ("supplier_gstin", "invoice_number", "invoice_date", "total_amount")
UNSAFE_VALUE_CONFIDENCE = 0.3  # confidence given to a value that had to be truncated
# fields with no validator of their own: the value must be findable in the OCR text or the invoice goes to review
GROUNDED_FIELDS = ("supplier_name", "supplier_gstin", "invoice_number", "invoice_date")
UNGROUNDED_CONFIDENCE = (
    0.5  # below any sensible verification threshold, so it forces needs_review
)


def _safe_decimal(value):
    return safe_decimal(value)


def _safe_date(value):
    if value is None:
        return None
    if isinstance(value, str):
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%m-%y"):
            try:
                return datetime.strptime(value, fmt).date()
            except ValueError:
                continue
    return None


def _apply_field(invoice: Invoice, field_name: str, value) -> bool:
    """Set the field. Returns True if the value had to be truncated to fit its column
    (information lost) -- the caller then lowers that field's confidence so the invoice
    is routed to human review instead of crashing the commit."""
    if field_name in MONEY_FIELDS:
        setattr(invoice, field_name, _safe_decimal(value))
    elif field_name in DATE_FIELDS:
        setattr(invoice, field_name, _safe_date(value))
    elif field_name in LIST_FIELDS:
        # llm_verification._clean_line_items() already returns a plain
        # list[dict] with normalized numeric sub-fields -- JSON column,
        # no further coercion needed here. An empty list is a valid,
        # meaningful result (model looked and found no line-item table),
        # distinct from None (field never resolved at all) -- preserve
        # that distinction rather than collapsing [] to None.
        setattr(invoice, field_name, value if isinstance(value, list) else None)
    elif field_name in TEXT_FIELDS:
        cleaned, unsafe = clean_text_field(field_name, value)
        setattr(invoice, field_name, cleaned)
        return unsafe
    else:
        setattr(invoice, field_name, value)
    return False


@celery_app.task(bind=True, name="extract_invoice_fields")
def extract_invoice_fields(self, invoice_id: str):
    db = SessionLocal()
    try:
        invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
        if invoice is None:
            return {"error": f"invoice {invoice_id} not found"}

        # a stale or duplicate delivery (e.g. a message redelivered after a worker
        # restart) must never overwrite an invoice that has already finished extraction
        # or holds human work. Legitimate runs always arrive as uploaded/processing:
        # /reprocess sets 'uploaded' first, and a quota requeue stays 'processing'.
        if not extraction_may_run(invoice.status):
            logger.warning(
                "skipping stale extraction task for invoice %s (status %s)",
                invoice_id,
                getattr(invoice.status, "value", invoice.status),
            )
            return {"invoice_id": invoice_id, "skipped": "not awaiting extraction"}

        invoice.status = InvoiceStatus.PROCESSING
        db.commit()

        file_bytes = download_file(invoice.storage_object_name)
        ocr_result = run_ocr(file_bytes, invoice.content_type)
        extracted = ocr_result.get("extracted", {})
        # pulled out immediately -- raw bytes can never go into raw_ocr_output
        # (a JSON column) or it crashes the commit at the very end of this task
        first_page_png = ocr_result.pop("first_page_png", None)

        # a rerun starts from a blank slate, so values and confidences always come
        # from the same run. Previously a field this run did not find kept its old value
        # but lost its confidence entry. Placed after OCR so an OCR crash leaves the
        # old data untouched (the except handler below rolls back).
        for f in ALL_VERIFIABLE_FIELDS:
            setattr(invoice, f, None)

        field_confidence = {}
        # GSTINs printed in the buyer block ("Bill To"); never valid as the supplier's
        buyer_gstins = list((extracted.get("buyer_gstins") or {}).get("value") or [])

        # -- pass 1: heuristic (regex/OCR-line) extraction, same as Phase 1 --
        # line_items is deliberately NOT in this tuple -- ocr_extraction.py's
        # heuristic pass has no table-parsing logic, so it never appears in
        # `extracted` and this loop has nothing to copy for it. It's handled
        # entirely by pass 2 below.
        for field_name in (
            "supplier_gstin",
            "invoice_number",
            "invoice_date",  # NEW (text layer): only digital PDFs produce it; the OCR path never does
            "total_amount",
            "subtotal_amount",
            "cgst_amount",
            "sgst_amount",
            "igst_amount",
        ):
            if field_name in extracted:
                unsafe = _apply_field(
                    invoice, field_name, extracted[field_name]["value"]
                )
                field_confidence[field_name] = (
                    min(extracted[field_name]["confidence"], UNSAFE_VALUE_CONFIDENCE)
                    if unsafe
                    else extracted[field_name]["confidence"]
                )

        # -- pass 2: confidence-gated LLM verification (Phase 2) --
        # only fields missing entirely or below threshold get sent -- fields
        # the heuristic pass was already confident about are left alone,
        # keeping API usage minimal. line_items is always missing from
        # field_confidence at this point, so it's always included here.
        threshold = settings.llm_verification_confidence_threshold
        fields_needing_verification = [
            f
            for f in ALL_VERIFIABLE_FIELDS
            if f not in field_confidence or field_confidence[f] < threshold
        ]

        heuristic_values = {
            f: (
                getattr(invoice, f, None).isoformat()
                if f in DATE_FIELDS and getattr(invoice, f, None)
                else (
                    str(getattr(invoice, f))
                    if getattr(invoice, f, None) is not None
                    else None
                )
            )
            for f in fields_needing_verification
            if f not in LIST_FIELDS  # line_items has no scalar heuristic value
        }

        verification_results = {}
        llm_usage: dict = {}
        llm_attempted = False
        if fields_needing_verification and first_page_png:
            llm_attempted = True
            try:
                verification_results = verify_fields(
                    first_page_png,
                    fields_needing_verification,
                    heuristic_values,
                    exclude_values=(
                        {"supplier_gstin": buyer_gstins} if buyer_gstins else None
                    ),
                    usage_sink=llm_usage,
                )
            except LLMQuotaExhausted as quota_exc:
                # daily token cap reached: do NOT finish the invoice degraded.
                # Park it as PROCESSING and requeue the whole task after the wait
                # Groq told us. Only after MAX_DEFERRALS requeues do we give up
                # and fall back to heuristics-only (flagged quota_exhausted).
                attempt = self.request.retries
                if attempt < MAX_DEFERRALS:
                    invoice.status = InvoiceStatus.PROCESSING
                    invoice.field_confidence = field_confidence  # keep values and confidences from the same run
                    invoice.raw_ocr_output = {
                        "quota_deferred": {
                            "attempt": attempt + 1,
                            "retry_in_seconds": quota_exc.countdown,
                            "reason": str(quota_exc)[:300],
                        }
                    }
                    db.commit()
                    raise self.retry(
                        exc=quota_exc,
                        countdown=quota_exc.countdown,
                        max_retries=MAX_DEFERRALS,
                    )
                verification_results = {}
                ocr_result["verification_error"] = str(quota_exc)
                ocr_result["quota_exhausted"] = True
            except Exception as verification_exc:
                # verification pass failing should degrade to heuristic-only
                # results, not take down the whole extraction task
                verification_results = {}
                ocr_result["verification_error"] = str(verification_exc)

        # line_items is always requested and [] is a valid answer, so a healthy LLM
        # reply is never empty. An empty result means the response was empty, unparseable
        # or refused. Record it instead of treating it as a clean success.
        if (
            llm_attempted
            and settings.groq_api_key
            and not verification_results
            and "verification_error" not in ocr_result
        ):
            ocr_result["verification_error"] = (
                "LLM returned no usable fields (empty or unparseable response)"
            )

        for field_name, result in verification_results.items():
            # LLM result only overrides the heuristic value when it's at
            # least as confident -- an LLM guess below what we already had
            # isn't an improvement. line_items has no heuristic value to
            # compare against (existing_confidence defaults to 0.0), so
            # any confidence the model reports is accepted.
            existing_confidence = field_confidence.get(field_name, 0.0)
            if result["confidence"] >= existing_confidence:
                unsafe = _apply_field(invoice, field_name, result["value"])
                field_confidence[field_name] = (
                    min(result["confidence"], UNSAFE_VALUE_CONFIDENCE)
                    if unsafe
                    else result["confidence"]
                )

        # last line of defence: whatever produced it, the supplier GSTIN must not be one
        # printed in the buyer block. Drop it and force human review (see needs_review below).
        buyer_gstin_dropped = False
        if buyer_gstins and normalize_gstin(invoice.supplier_gstin) in {
            normalize_gstin(g) for g in buyer_gstins
        }:
            invoice.supplier_gstin = None
            field_confidence.pop("supplier_gstin", None)
            buyer_gstin_dropped = True
            ocr_result["buyer_gstin_dropped"] = True

        # grounding: two independent readers (OCR and LLM) must agree the value is on the page
        ocr_text = " ".join(
            line.get("text", "")
            for page in ocr_result.get("pages", [])
            for line in page.get("lines", [])
        )
        ungrounded = []
        for f in GROUNDED_FIELDS:
            if is_grounded(f, getattr(invoice, f, None), ocr_text) is False:
                ungrounded.append(f)
                field_confidence[f] = min(
                    field_confidence.get(f, 1.0), UNGROUNDED_CONFIDENCE
                )
        ocr_result["ungrounded_fields"] = ungrounded
        ocr_result["llm_usage"] = llm_usage

        invoice.field_confidence = field_confidence
        ocr_result["llm_verification"] = verification_results
        invoice.raw_ocr_output = ocr_result

        # free, deterministic accuracy layer -- runs regardless of OCR/LLM confidence
        invoice.gstin_checksum_valid = validate_gstin_checksum(invoice.supplier_gstin)
        invoice.totals_reconciled = validate_totals_reconciliation(
            subtotal=invoice.subtotal_amount,
            cgst=invoice.cgst_amount,
            sgst=invoice.sgst_amount,
            igst=invoice.igst_amount,
            total=invoice.total_amount,
        )

        # Duplicate detection (Phase 3) -- exact DB match first, then
        # ChromaDB near-match. Sets invoice.duplicate_status directly;
        # does not commit or raise on its own. A Chroma outage degrades
        # to "near-match check skipped," not a failed extraction -- see
        # duplicate_detection.check_near_duplicate.
        detect_duplicates(db, invoice)

        # low-confidence fields, failed validation, or a detected duplicate
        # all route to human review rather than being silently accepted --
        # this is the exception-queue logic from the brief, applied at
        # extraction time. A flagged duplicate does NOT block approval by
        # itself (unlike failed GSTIN/totals validation, see invoices.py) --
        # it only ensures a human sees it before it moves past this status.
        low_confidence = any(c < threshold for c in field_confidence.values())
        failed_validation = (
            invoice.gstin_checksum_valid == "invalid"
            or invoice.totals_reconciled == "invalid"
        )
        is_duplicate = invoice.duplicate_status in ("exact", "near")
        # an invoice with no supplier GSTIN / number / date / total is never "extracted"
        # cleanly, even when everything that WAS found looked confident
        missing_core = any(getattr(invoice, f) is None for f in CORE_FIELDS)

        invoice.status = (
            InvoiceStatus.NEEDS_REVIEW
            if (
                low_confidence
                or failed_validation
                or is_duplicate
                or missing_core
                or buyer_gstin_dropped
                or "verification_error"
                in ocr_result  # a failed LLM pass is never auto-accepted
            )
            else InvoiceStatus.EXTRACTED
        )

        db.commit()
        return {"invoice_id": invoice_id, "status": invoice.status.value}

    except Retry:
        # a deliberate quota requeue: let Celery schedule it, do not treat as failure
        raise
    except Exception as exc:
        logger.exception("extract_invoice_fields failed for invoice %s", invoice_id)
        db.rollback()
        invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
        if invoice:
            invoice.status = InvoiceStatus.NEEDS_REVIEW
            # keep the reason on the row so a reviewer (and the benchmark) can see why it is empty
            invoice.raw_ocr_output = {
                "task_error": f"{type(exc).__name__}: {str(exc)[:500]}"
            }
            db.commit()
        return {
            "invoice_id": invoice_id,
            "status": "needs_review",
            "error": f"{type(exc).__name__}: {str(exc)[:200]}",
        }
    finally:
        db.close()
