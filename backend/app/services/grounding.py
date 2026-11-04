"""
Grounding check: is a value the LLM reported actually PRESENT in the page's OCR text?

Why: the checksum and totals validators cannot see names, invoice numbers or dates. In the benchmark the
LLM wrote "Kapor" for "Kapoor" (clean digital PDF) and read July as January; both went through as
`extracted`. Two independent readers (OCR + LLM) disagreeing is a cheap, free signal worth a human look.

Returns True (found), False (NOT found -> disagreement), or None (cannot verify: no usable OCR text).
Pure functions, no DB/framework imports.
"""

import re
from datetime import date, datetime

_LEGAL = {"pvt", "private", "ltd", "limited", "llp", "co", "and", "the", "ms", "m"}
_MONTHS = [
    "JANUARY",
    "FEBRUARY",
    "MARCH",
    "APRIL",
    "MAY",
    "JUNE",
    "JULY",
    "AUGUST",
    "SEPTEMBER",
    "OCTOBER",
    "NOVEMBER",
    "DECEMBER",
]
MIN_OCR_CHARS = 30  # below this the OCR text is too thin to judge anything


def _alnum(s) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(s or "").upper())


def _name_core(name: str) -> str:
    """Company name without legal suffixes / punctuation: 'Kapoor Enterprises Pvt. Ltd.' -> KAPOORENTERPRISES"""
    # single characters are dropped too: "M/S" (messrs) splits into "M" and "S", initials rarely identify anyone
    tokens = [
        t
        for t in re.findall(r"[A-Za-z0-9]+", name or "")
        if len(t) > 1 and t.lower() not in _LEGAL
    ]
    return _alnum("".join(tokens))


def _as_date(value) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value).strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _ordinal_suffix(n: int) -> str:
    if 10 <= n % 100 <= 20:
        return "TH"
    return {1: "ST", 2: "ND", 3: "RD"}.get(n % 10, "TH")


def date_variants(d: date) -> set[str]:
    """All alphanumeric spellings of a date an invoice might print (separators removed).

    Day-first numeric forms (18/05/2026), day-first with a month name (18-May-2026, 18th May 2026),
    year-first numeric (2026/05/18) and month-NAME-first (May 18, 2026). Numeric month-first
    (05/18/2026) is deliberately NOT accepted: 05/06/2026 is 5 June on an Indian invoice, and accepting
    the 6 May reading too would let a day/month swap pass as "grounded"."""
    days = {f"{d.day}", f"{d.day:02d}"}
    names = {_MONTHS[d.month - 1], _MONTHS[d.month - 1][:3]}
    months = {f"{d.month}", f"{d.month:02d}"} | names
    years = {f"{d.year}", f"{d.year % 100:02d}"}
    out = {a + b + c for a in days for b in months for c in years}  # D M Y
    out |= {
        f"{d.year}{d.month:02d}{d.day:02d}",
        f"{d.year}{d.month}{d.day}",
    }  # Y M D, numeric
    suffix = _ordinal_suffix(d.day)
    out |= {a + suffix + b + c for a in days for b in names for c in years}  # 18th May 2026
    out |= {
        b + a + s + c for b in names for a in days for s in ("", suffix) for c in years
    }  # May 18, 2026 / May 18th, 2026
    return out


def is_grounded(field: str, value, ocr_text: str) -> bool | None:
    haystack = _alnum(ocr_text)
    if len(haystack) < MIN_OCR_CHARS or value is None or value == "":
        return None
    if field in ("supplier_gstin", "invoice_number"):
        needle = _alnum(value)
        return None if not needle else needle in haystack
    if field == "supplier_name":
        needle = _name_core(str(value))
        return None if len(needle) < 4 else needle in haystack
    if field == "invoice_date":
        d = _as_date(value)
        return None if d is None else any(v in haystack for v in date_variants(d))
    return None