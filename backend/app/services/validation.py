"""
Deterministic, zero-cost validation that catches a large share of OCR
errors without needing better OCR. Run on every extraction before it's
shown to a human reviewer.
"""

from decimal import Decimal

_GSTIN_CODEPOINTS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def validate_gstin_checksum(gstin: str | None) -> str:
    """
    GSTIN is 15 chars; the 15th is a checksum digit computed over the first
    14 using a modulo-36 weighted algorithm. Returns:

      'not_checked' -- nothing was extracted (None / empty). Approval is allowed
                       through, because a missing GSTIN is not a wrong one.
      'invalid'     -- a value WAS extracted but it is not a valid GSTIN: wrong
                       length, characters outside 0-9/A-Z, or a failed checksum.
                       Approval is blocked until a human corrects it.
      'valid'       -- 15 characters and the checksum matches.

    Previously a malformed value (e.g. 14 characters from a dropped OCR digit)
    returned 'not_checked', which the approve endpoint lets through. A value that
    was extracted but can't be a GSTIN is an error, not an absence.
    """
    if gstin is None or not gstin.strip():
        return "not_checked"

    gstin = gstin.strip().upper()
    if len(gstin) != 15 or any(ch not in _GSTIN_CODEPOINTS for ch in gstin):
        return "invalid"

    factor = 1
    total = 0
    mod = 36
    for ch in gstin[:-1]:
        digit = _GSTIN_CODEPOINTS.index(ch)
        product = factor * digit
        digit = (product // mod) + (product % mod)
        total += digit
        factor = 2 if factor == 1 else 1

    check_digit_index = (mod - (total % mod)) % mod
    expected_check_char = _GSTIN_CODEPOINTS[check_digit_index]

    return "valid" if expected_check_char == gstin[-1] else "invalid"


def validate_totals_reconciliation(
    subtotal: Decimal | None,
    cgst: Decimal | None,
    sgst: Decimal | None,
    igst: Decimal | None,
    total: Decimal | None,
    tolerance: Decimal = Decimal("0.02"),
) -> str:
    """
    Checks subtotal + tax components == total, within a small tolerance
    for rounding. Returns 'valid', 'invalid', or 'not_checked' if fields
    needed for the check weren't extracted.
    """
    if subtotal is None or total is None:
        return "not_checked"

    tax_sum = (cgst or Decimal("0")) + (sgst or Decimal("0")) + (igst or Decimal("0"))
    expected_total = subtotal + tax_sum

    return "valid" if abs(expected_total - total) <= tolerance else "invalid"
