"""
Pure rules that decide whether two invoices are really the same document.
Embedding similarity only finds candidates; these rules confirm them.
No DB / Chroma imports, so they are trivially unit-testable.
"""

import re


def _norm_id(value) -> str:
    """Uppercase alphanumerics only: 'SI/2958' and 'si-2958' compare equal."""
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())


def _norm_name(value) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", str(value or "").lower()).split())


def _within_one_edit(a: str, b: str) -> bool:
    """True if the strings are equal or differ by one substitution/insertion/deletion
    (the typical OCR slip: '1' read as 'I', a dropped character)."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = j = edits = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            i += 1
            j += 1
            continue
        edits += 1
        if edits > 1:
            return False
        if len(a) == len(b):
            i += 1
        j += 1
    edits += (len(b) - j) + (len(a) - i)
    return edits <= 1


def same_supplier(a: dict, b: dict) -> bool:
    """GSTIN is the identity when both have one (allowing one OCR slip). Only when a
    GSTIN is missing do we fall back to an exact normalized name match."""
    ga, gb = _norm_id(a.get("supplier_gstin")), _norm_id(b.get("supplier_gstin"))
    if ga and gb:
        return _within_one_edit(ga, gb)
    na, nb = _norm_name(a.get("supplier_name")), _norm_name(b.get("supplier_name"))
    return bool(na and nb and na == nb)


def is_near_duplicate(a: dict, b: dict) -> bool:
    """
    a, b: dicts with supplier_gstin, supplier_name, invoice_number, invoice_date,
    total_amount. A near-duplicate is the same supplier AND one of:
      - the same invoice number (normalized), e.g. resubmitted with a corrected total
      - an invoice number one OCR slip apart AND the same total
      - the same total AND the same date (invoice number retyped differently)
    Consecutive numbers (A-1361 / A-1362) with different totals are NOT duplicates.
    """
    if not same_supplier(a, b):
        return False
    na, nb = _norm_id(a.get("invoice_number")), _norm_id(b.get("invoice_number"))
    ta, tb = a.get("total_amount"), b.get("total_amount")
    da, db_ = a.get("invoice_date"), b.get("invoice_date")
    total_equal = ta is not None and tb is not None and ta == tb
    date_equal = da is not None and db_ is not None and da == db_
    number_equal = bool(na) and na == nb
    number_close = len(na) >= 4 and len(nb) >= 4 and _within_one_edit(na, nb)
    return (
        number_equal or (number_close and total_equal) or (total_equal and date_equal)
    )
