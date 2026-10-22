"""Payment-terms -> due date. Pure functions.

payment_terms is free text from OCR ("Net 30", "30 days", "Due on receipt", ...).
When terms are missing/unparseable we ASSUME 30 days and flag it so the UI/reminders
can say the due date is an assumption.
"""

import re
from datetime import date, timedelta

DEFAULT_TERMS_DAYS = 30
_IMMEDIATE = re.compile(
    r"\b(immediate|immediately|on receipt|upon receipt|due on receipt|advance|prepaid|cod|on delivery)\b",
    re.I,
)


def parse_terms_days(terms: str | None) -> int | None:
    if not terms:
        return None
    if _IMMEDIATE.search(terms):
        return 0
    m = re.search(r"(\d{1,3})\s*(?:days?|d)\b", terms, re.I) or re.search(
        r"net\s*(\d{1,3})", terms, re.I
    )
    return int(m.group(1)) if m else None


def compute_due_date(
    invoice_date: date | None, terms: str | None, default_days: int = DEFAULT_TERMS_DAYS
) -> tuple[date | None, bool]:
    """Returns (due_date, assumed). due_date is None only when invoice_date is unknown."""
    if invoice_date is None:
        return None, True
    days = parse_terms_days(terms)
    if days is None:
        return invoice_date + timedelta(days=default_days), True
    return invoice_date + timedelta(days=days), False
