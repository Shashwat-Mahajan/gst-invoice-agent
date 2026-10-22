"""
Make extracted values safe to store BEFORE they touch the database.

Why this exists: supplier_gstin is a 15-character column. When the OCR/LLM pass returned a longer
string, the commit raised "Data too long for column 'supplier_gstin'", the task's error handler rolled
back, and the invoice ended up as an EMPTY needs_review row with all extraction work thrown away.
The same class of crash exists for other bounded columns and for out-of-range money values.

Pure functions, no DB or framework imports.
"""

import re
from decimal import Decimal, InvalidOperation

# column sizes from app/models/invoice.py
MAX_LEN = {
    "supplier_gstin": 15,
    "invoice_number": 100,
    "supplier_name": 255,
    "payment_terms": 255,
}
MAX_MONEY = Decimal("9999999999.99")  # Numeric(12, 2)
_GSTIN_ANY = re.compile(r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]")


def safe_decimal(value) -> Decimal | None:
    """Decimal rounded to 2 places, or None if unparseable / NaN / infinite / too large for Numeric(12,2)."""
    if value is None:
        return None
    try:
        d = Decimal(str(value).strip())
        if not d.is_finite() or abs(d) > MAX_MONEY:
            return None
        return d.quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


def normalize_gstin(value) -> str | None:
    """Uppercase, whitespace removed; None if nothing is left."""
    if value is None:
        return None
    s = re.sub(r"\s+", "", str(value)).upper()
    return s or None


def clean_text_field(field_name: str, value) -> tuple[str | None, bool]:
    """-> (value safe to store, unsafe). `unsafe` is True when information had to be thrown away
    (a truncation), so the caller should lower that field's confidence and force human review.
    """
    if value is None:
        return None, False
    s = str(value).strip()
    if field_name == "supplier_gstin":
        s = normalize_gstin(s) or ""
        m = _GSTIN_ANY.search(s)
        if m:  # a real GSTIN is embedded in extra text: keep just that
            return m.group(), False
        if len(s) > MAX_LEN["supplier_gstin"]:
            return s[: MAX_LEN["supplier_gstin"]], True
        return (s or None), False
    limit = MAX_LEN.get(field_name)
    if limit and len(s) > limit:
        return s[:limit], True
    return (s or None), False
