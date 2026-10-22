from decimal import Decimal as D
from app.services.validation import (
    validate_gstin_checksum as v,
    validate_totals_reconciliation as t,
)


def test_gstin():
    assert v("27AAPFU0939F1ZV") == "valid"  # your real, corrected GSTIN
    assert v("27aapfu0939f1zv") == "valid"  # case-insensitive
    assert v(" 27AAPFU0939F1ZV ") == "valid"  # surrounding whitespace ignored
    assert v("27AAPFU0939F1ZW") == "invalid"  # checksum fails
    assert (
        v("27LWNRW870P1ZM") == "invalid"
    )  # 14 chars (dropped digit): was 'not_checked'
    assert v("27AAPFU0939F1ZV1") == "invalid"  # 16 chars
    assert v("27AAPFU0939F1Z-") == "invalid"  # bad character
    assert (
        v(None) == "not_checked"
        and v("") == "not_checked"
        and v("   ") == "not_checked"
    )


def test_totals_unchanged():
    assert t(D("100"), D("9"), D("9"), None, D("118")) == "valid"
    assert t(D("100"), D("9"), D("9"), None, D("119")) == "invalid"
    assert t(None, None, None, None, D("1")) == "not_checked"
from decimal import Decimal as D
from app.services.validation import validate_gstin_checksum as v, validate_totals_reconciliation as t

def test_gstin():
    assert v("27AAPFU0939F1ZV") == "valid"          # your real, corrected GSTIN
    assert v("27aapfu0939f1zv") == "valid"          # case-insensitive
    assert v(" 27AAPFU0939F1ZV ") == "valid"        # surrounding whitespace ignored
    assert v("27AAPFU0939F1ZW") == "invalid"        # checksum fails
    assert v("27LWNRW870P1ZM") == "invalid"         # 14 chars (dropped digit): was 'not_checked'
    assert v("27AAPFU0939F1ZV1") == "invalid"       # 16 chars
    assert v("27AAPFU0939F1Z-") == "invalid"        # bad character
    assert v(None) == "not_checked" and v("") == "not_checked" and v("   ") == "not_checked"

def test_totals_unchanged():
    assert t(D("100"), D("9"), D("9"), None, D("118")) == "valid"
    assert t(D("100"), D("9"), D("9"), None, D("119")) == "invalid"
    assert t(None, None, None, None, D("1")) == "not_checked"