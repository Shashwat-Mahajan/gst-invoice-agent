"""
PaddleOCR-based extraction. This is the Phase 1 baseline extractor --
raw text/bbox detection plus simple heuristic field parsing (regex for
GSTIN pattern, keyword proximity for totals, etc). This is intentionally
naive; Phase 2 replaces the heuristic parsing with the confidence-gated
LLM verification pass for low-confidence fields, per the accuracy plan.

NEW: digital PDFs with a trustworthy text layer skip OCR entirely and are parsed
from their exact text (see text_layer.py).
"""

import re
from io import BytesIO

import numpy as np
from paddleocr import PaddleOCR
from PIL import Image
from pdf2image import convert_from_bytes

from app.services.field_sanitizing import safe_decimal  # NEW
from app.services.text_layer import extract_text_layer, find_invoice_date  # NEW
from app.services.validation import (  # CHANGED
    validate_gstin_checksum,
    validate_totals_reconciliation,
)

_ocr_engine: PaddleOCR | None = None

# NEW: confidence given to a value read from an exact text layer AND confirmed
# (amounts: subtotal + taxes = total). Above any LLM-verification threshold, so the
# LLM is not asked about it and cannot overwrite it.
EXACT_TEXT_CONFIDENCE = 0.99

GSTIN_PATTERN = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]\b")
# Used only against the whitespace-collapsed fallback text. Removing the spaces can glue the GSTIN onto the
# label before it ("GSTIN/UIN 27TF BHR 7199T1Z4" -> "GSTIN/UIN27TFBHR7199T1Z4": no word boundary before
# the digits) and onto the word after it. So: no \b at either end, just "not in the middle of a number".
# (Benchmark: PaddleOCR split the supplier GSTIN with spaces on 26 invoices, most with a "GSTIN/UIN" label.)
GSTIN_PATTERN_NO_TRAILING_BOUNDARY = re.compile(
    r"(?<!\d)\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]"
)

# Supplier details come first on Indian invoices; the buyer block starts at one of these
# markers. A GSTIN printed AFTER the marker is the buyer's and must never be taken as the
# supplier's. (Benchmark finding: when the supplier's GSTIN was garbled by OCR, the old
# "first regex match" rule silently returned the buyer's perfectly valid GSTIN, which no
# checksum can catch.)
BUYER_MARKER = re.compile(
    r"\b(?:bill(?:ed)?\s*to|ship(?:ped)?\s*to|sold\s*to|buyer|consignee|receiver)\b",
    re.IGNORECASE,
)
BUYER_MARKER_DESPACED = re.compile(
    r"billto|billedto|shipto|shippedto|soldto|buyer|consignee|receiver", re.IGNORECASE
)


# -- amount / label patterns --
# _PUNCT: PaddleOCR often adds a stray "." to a label ("Total Amount.", "Taxable Value.", "Date of Issue..") --
# the amount may follow after such punctuation. The lookahead stops a tax RATE ("9%") from ever being read as an
# amount, even if the rate group is skipped.
_PUNCT = r"[\s:.\-]*"
_MONEY = r"(?:rs\.?|inr|\u20b9)?\s*(\d[\d,]*(?:\.\d+)?)(?![\d,]|\.\d|\s*%)"
# optional tax rate printed between the label and the amount: "@9%", "@ 28%", "(9%)", "9%", "9 %"
_RATE = r"(?:@\s*)?(?:\(\s*)?(?:\d+(?:\.\d+)?\s*%\s*\)?)?"
INVOICE_NUMBER_LABEL = re.compile(
    r"(?:invoice|inv|bill)\s*(?:number|no\.?|#)", re.IGNORECASE
)
SUBTOTAL_RE = re.compile(
    r"(?:sub[\s\-]*total|taxable\s*(?:value|amount))" + _PUNCT + _MONEY, re.IGNORECASE
)
_TOTAL_RE = re.compile(
    r"(grand\s*)?total(?:\s*(?:amount|payable|value))*" + _PUNCT + _MONEY, re.IGNORECASE
)
# a decimal amount sitting right at the END of a text slice (used to find an amount printed before its label)
_TRAILING_AMOUNT = re.compile(r"(\d[\d,]*\.\d{2})\s*$")
_DATE_LIKE = re.compile(
    r"^\d{1,2}[-/. ][A-Za-z]{3,9}[-/. ]\d{2,4}$|^\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}$"
)
_GSTIN_SHAPE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]$", re.IGNORECASE)


def _overlaps(span: tuple[int, int], used: list[tuple[int, int]]) -> bool:
    return any(span[0] < u[1] and u[0] < span[1] for u in used)


def _find_total(text: str):
    """Grand total: prefer a 'Grand Total' match, else the LAST 'Total ...' that is not part of
    'Sub Total'/'Subtotal'. The last one wins because the payable total is printed after the rest.
    Returns (value, span) or None."""
    candidates = []
    for m in _TOTAL_RE.finditer(text):
        if re.search(r"sub[\s\-]*$", text[: m.start()], re.IGNORECASE):
            continue  # "Sub Total 1,000.00" is the subtotal, not the total
        candidates.append((bool(m.group(1)), m.group(2).replace(",", ""), m.span(2)))
    if not candidates:
        return None
    grand = [c for c in candidates if c[0]]
    chosen = (grand or candidates)[-1]
    return chosen[1], chosen[2]


def _find_invoice_number(text: str) -> str | None:
    """The token after an 'Invoice No.' / 'Bill No.' / 'Inv #' label that looks like an invoice number.
    On rotated scans OCR emits the label column before the value column ("Invoice No." "Bill To:" "INV-2026-33545"),
    so up to a few intervening label words are skipped. Dates, amounts, phone numbers, bare years and GSTINs are
    never taken as an invoice number."""
    for m in INVOICE_NUMBER_LABEL.finditer(text):
        for tok in text[m.end() :].split()[:6]:
            tok = tok.strip(":.,;")
            if not re.search(r"\d", tok):
                continue  # another label ("Dated", "Bill", "To:"): keep looking
            if (
                len(tok) < 3
                or not re.fullmatch(r"[A-Za-z0-9\-/]+", tok)
                or _DATE_LIKE.match(tok)
                or re.fullmatch(r"\d[\d,]*\.\d{1,2}", tok)
                or re.fullmatch(r"\d{10}", tok)
                or re.fullmatch(r"(?:19|20)\d{2}", tok)
                or _GSTIN_SHAPE.match(tok)
            ):
                continue
            return tok
    return None


# OCR confuses look-alike characters. GSTIN layout by position: 2 digits, 5 letters, 4 digits, 1 letter,
# 1 alphanumeric, "Z", 1 alphanumeric (checksum).
_GSTIN_SHAPE_CODE = "DDLLLLLDDDDLXZX"
_TO_DIGIT = {
    "O": "0",
    "Q": "0",
    "I": "1",
    "L": "1",
    "S": "5",
    "B": "8",
    "Z": "2",
    "G": "6",
}
_TO_LETTER = {"0": "O", "1": "I", "5": "S", "8": "B", "2": "Z", "6": "G"}
_GSTIN_LABEL_DESPACED = re.compile(r"GST(?:IN)?(?:/UIN)?(?:NO)?[:.]*")


def _repair_gstin(window: str) -> str | None:
    """Fix look-alike characters by position; accept ONLY if the GSTIN checksum then validates, so a repair can
    never turn a genuinely wrong value into a plausible one except by a 1-in-36 coincidence.
    """
    if len(window) != 15:
        return None
    out = []
    for ch, kind in zip(window, _GSTIN_SHAPE_CODE):
        if kind == "D" and not ch.isdigit():
            ch = _TO_DIGIT.get(ch)
        elif kind == "L" and not ch.isalpha():
            ch = _TO_LETTER.get(ch)
        elif kind == "Z" and ch != "Z":
            ch = "Z" if ch == "2" else None
        if ch is None:
            return None
        out.append(ch)
    fixed = "".join(out)
    return fixed if validate_gstin_checksum(fixed) == "valid" else None


def get_ocr_engine() -> PaddleOCR:
    global _ocr_engine
    if _ocr_engine is None:
        # lang='en' covers Latin-script invoices; Indian GST invoices are
        # predominantly English/numeral -- revisit if regional-script
        # invoices show up in the benchmark set.
        _ocr_engine = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
    return _ocr_engine


def _file_to_images(file_bytes: bytes, content_type: str) -> list[Image.Image]:
    if content_type == "application/pdf":
        return convert_from_bytes(file_bytes)
    return [Image.open(BytesIO(file_bytes)).convert("RGB")]


# NEW
def _run_text_layer(file_bytes: bytes, layer: list[list[str]]) -> dict:
    """Digital PDF: exact text instead of OCR. Same return shape as run_ocr. Only page 1 is
    rendered (it is the only page the LLM pass looks at)."""
    pages = [
        {"lines": [{"text": ln, "confidence": 1.0, "bbox": []} for ln in page_lines]}
        for page_lines in layer
    ]
    all_text_lines = [(ln, 1.0) for page_lines in layer for ln in page_lines]
    extracted = _heuristic_extract(all_text_lines, exact=True)

    first_page_png = None
    first = convert_from_bytes(file_bytes, first_page=1, last_page=1)
    if first:
        buf = BytesIO()
        first[0].save(buf, format="PNG")
        first_page_png = buf.getvalue()
    return {
        "pages": pages,
        "extracted": extracted,
        "first_page_png": first_page_png,
        "text_source": "pdf_text_layer",
    }


def run_ocr(file_bytes: bytes, content_type: str) -> dict:
    """
    Returns raw OCR output: full text lines with confidence scores,
    plus a first-pass heuristic field extraction. Structure:
    {
        "pages": [{"lines": [{"text": str, "confidence": float, "bbox": [...]}]}],
        "extracted": {field_name: {"value": ..., "confidence": float}, ...}
    }
    """
    # NEW: digital PDFs use their exact text layer; anything else falls through to OCR
    if content_type == "application/pdf":
        layer = extract_text_layer(file_bytes)
        if layer is not None:
            return _run_text_layer(file_bytes, layer)

    engine = get_ocr_engine()
    images = _file_to_images(file_bytes, content_type)

    pages = []
    all_text_lines: list[tuple[str, float]] = []

    for image in images:
        result = engine.ocr(np.array(image), cls=True)
        lines = []
        for page_result in result or []:
            for detection in page_result or []:
                bbox, (text, confidence) = detection
                lines.append(
                    {"text": text, "confidence": float(confidence), "bbox": bbox}
                )
                all_text_lines.append((text, float(confidence)))
        pages.append({"lines": lines})

    extracted = _heuristic_extract(all_text_lines)

    first_page_png = None
    if images:
        buf = BytesIO()
        images[0].save(buf, format="PNG")
        first_page_png = buf.getvalue()

    # first_page_png (raw bytes) is returned as a top-level key, NOT nested
    # inside anything that gets persisted to the raw_ocr_output JSON column --
    # callers must pop it before storing the rest of this dict in the DB
    return {"pages": pages, "extracted": extracted, "first_page_png": first_page_png}


def _split_gstins(
    text: str, pattern: re.Pattern, marker: re.Pattern
) -> tuple[list[str], list[str]]:
    """GSTINs found before the buyer marker (supplier candidates) and after it (buyer's)."""
    m = marker.search(text)
    cut = m.start() if m else None
    supplier, buyer = [], []
    for g in pattern.finditer(text):
        (buyer if cut is not None and g.start() >= cut else supplier).append(g.group())
    return supplier, buyer


def _extract_gstins(full_text: str) -> tuple[str | None, list[str]]:
    """-> (supplier GSTIN or None, GSTINs seen in the buyer block).

    Returns None for the supplier rather than guessing when the only GSTIN on the page
    sits in the buyer block: an unresolved field gets verified from the image by the LLM
    pass, a wrong-but-valid one slips straight through."""
    supplier, buyer = _split_gstins(full_text, GSTIN_PATTERN, BUYER_MARKER)
    if not supplier:
        # OCR sometimes inserts spurious spaces mid-token (seen here as
        # "27AAP FU0939F1ZV" instead of "27AAPFU0939F1ZV") -- search a
        # whitespace-collapsed copy as a fallback. False-positive risk is low
        # since the GSTIN pattern is specific (15 chars, fixed digit/letter
        # structure), so merging adjacent words rarely produces a match.
        despaced = re.sub(r"\s+", "", full_text).upper()
        d_supplier, d_buyer = _split_gstins(
            despaced, GSTIN_PATTERN_NO_TRAILING_BOUNDARY, BUYER_MARKER_DESPACED
        )
        supplier = d_supplier
        buyer = buyer + [g for g in d_buyer if g not in buyer]
        if not supplier:
            # last resort: a label ("GSTIN/UIN", "GST No.") followed by 15 characters that become a valid
            # GSTIN once look-alikes are fixed ("O7KVJTD2221P1Z2" -> "07KVJTD2221P1Z2"), before the buyer block
            marker = BUYER_MARKER_DESPACED.search(despaced)
            cut = marker.start() if marker else len(despaced)
            for lm in _GSTIN_LABEL_DESPACED.finditer(despaced):
                if lm.start() >= cut:
                    break
                fixed = _repair_gstin(despaced[lm.end() : lm.end() + 15])
                if fixed:
                    supplier = [fixed]
                    break
    return (supplier[0] if supplier else None), list(dict.fromkeys(buyer))


# NEW
def _apply_exact_confidence(extracted: dict) -> None:
    """Text-layer values are exact, but the regex can still pick the wrong token, so confidence
    is raised only where something confirms it: the invoice number is read from an exact
    'Invoice No.'-style label; the amounts only when subtotal + taxes = total."""
    if "invoice_number" in extracted:
        extracted["invoice_number"]["confidence"] = EXACT_TEXT_CONFIDENCE

    amount_fields = (
        "subtotal_amount",
        "cgst_amount",
        "sgst_amount",
        "igst_amount",
        "total_amount",
    )
    values = {
        f: safe_decimal(extracted[f]["value"]) if f in extracted else None
        for f in amount_fields
    }
    if values["subtotal_amount"] is None or values["total_amount"] is None:
        return
    status = validate_totals_reconciliation(
        subtotal=values["subtotal_amount"],
        cgst=values["cgst_amount"],
        sgst=values["sgst_amount"],
        igst=values["igst_amount"],
        total=values["total_amount"],
    )
    if status == "valid":
        for f in amount_fields:
            if f in extracted:
                extracted[f]["confidence"] = EXACT_TEXT_CONFIDENCE


def _heuristic_extract(
    text_lines: list[tuple[str, float]], exact: bool = False  # CHANGED: exact flag
) -> dict:
    """
    Naive first-pass field extraction via regex/keyword matching.
    Deliberately simple for Phase 1 -- this is the baseline that Phase 2's
    LLM verification pass and, later, the fine-tuned extraction model
    improve on. Every field carries the OCR line confidence it was found
    on, which feeds directly into the confidence-gating logic.

    exact=True: the lines come from a PDF text layer (no OCR errors). Adds the invoice
    date and raises the confidence of values that are confirmed (see _apply_exact_confidence).
    """
    extracted: dict = {}
    full_text = " ".join(t for t, _ in text_lines)

    supplier_gstin, buyer_gstins = _extract_gstins(full_text)
    if supplier_gstin:
        conf = next(
            (c for t, c in text_lines if supplier_gstin in t.replace(" ", "")),
            0.5,
        )
        extracted["supplier_gstin"] = {"value": supplier_gstin, "confidence": conf}
    if buyer_gstins:
        # not a stored field: lets tasks.py tell the LLM pass (and its own guard) which
        # GSTINs belong to the buyer so they are never accepted as the supplier's
        extracted["buyer_gstins"] = {"value": buyer_gstins, "confidence": 1.0}

    # Invoice number: see _find_invoice_number (digit required; tolerates the label-column-first reading order).
    invoice_number = _find_invoice_number(full_text)
    if invoice_number:
        extracted["invoice_number"] = {
            "value": invoice_number,
            "confidence": 0.5,
        }  # heuristic, not an OCR line score

    consumed: list[tuple[int, int]] = (
        []
    )  # text spans already taken as an amount, so one number is never used twice

    total = _find_total(full_text)
    if total is not None:
        extracted["total_amount"] = {"value": total[0], "confidence": 0.5}
        consumed.append(total[1])

    subtotal_match = SUBTOTAL_RE.search(full_text)
    if subtotal_match:
        extracted["subtotal_amount"] = {
            "value": subtotal_match.group(1).replace(",", ""),
            "confidence": 0.5,
        }
        consumed.append(subtotal_match.span(1))

    for tax_label, field_name in (
        ("cgst", "cgst_amount"),
        ("sgst", "sgst_amount"),
        ("igst", "igst_amount"),
    ):
        tax_match = re.search(
            rf"{tax_label}\s*{_RATE}{_PUNCT}{_MONEY}", full_text, re.IGNORECASE
        )
        if tax_match:
            extracted[field_name] = {
                "value": tax_match.group(1).replace(",", ""),
                "confidence": 0.5,
            }
            consumed.append(tax_match.span(1))
            continue
        # No amount after the label. On scans OCR sometimes prints the amount BEFORE its label
        # ("7,135.54  7,135.54  Output SGST"): take the amount directly in front of the label, but only a number
        # no other field has already claimed. (The totals check still catches a wrong pick.)
        for label_match in re.finditer(
            rf"(?:output\s*|input\s*)?{tax_label}", full_text, re.IGNORECASE
        ):
            amount = _TRAILING_AMOUNT.search(full_text[: label_match.start()])
            if amount and not _overlaps(amount.span(1), consumed):
                extracted[field_name] = {
                    "value": amount.group(1).replace(",", ""),
                    "confidence": 0.5,
                }
                consumed.append(amount.span(1))
                break

    # NEW: exact text layer -> invoice date, and confidence for confirmed values
    if exact:
        invoice_date = find_invoice_date(full_text)
        if invoice_date:
            extracted["invoice_date"] = {
                "value": invoice_date,
                "confidence": EXACT_TEXT_CONFIDENCE,
            }
        _apply_exact_confidence(extracted)

    return extracted
