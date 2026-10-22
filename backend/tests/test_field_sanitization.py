from decimal import Decimal as D
from app.services.field_sanitizing import (
    safe_decimal,
    clean_text_field,
    normalize_gstin,
)


def test_safe_decimal():
    assert safe_decimal("1,234.5".replace(",", "")) == D("1234.50")
    assert safe_decimal("118000") == D("118000.00")
    assert safe_decimal(None) is None and safe_decimal("abc") is None
    assert safe_decimal("NaN") is None and safe_decimal("Infinity") is None
    assert safe_decimal("99999999999999") is None  # would overflow Numeric(12,2)
    assert safe_decimal("9999999999.99") == D("9999999999.99")


def test_gstin_cleaning():
    assert clean_text_field("supplier_gstin", "27AAPFU0939F1ZV") == (
        "27AAPFU0939F1ZV",
        False,
    )
    assert clean_text_field("supplier_gstin", "27AAP FU0939F1ZV") == (
        "27AAPFU0939F1ZV",
        False,
    )
    assert clean_text_field("supplier_gstin", "GSTIN: 27aapfu0939f1zv (supplier)") == (
        "27AAPFU0939F1ZV",
        False,
    )
    v, unsafe = clean_text_field("supplier_gstin", "ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    assert len(v) == 15 and unsafe is True  # used to crash the commit
    assert clean_text_field("supplier_gstin", "27LWNRW870P1ZM") == (
        "27LWNRW870P1ZM",
        False,
    )  # 14 chars kept; validator flags it
    assert clean_text_field("supplier_gstin", "   ") == (None, False)
    assert clean_text_field("supplier_gstin", None) == (None, False)


def test_other_text_limits():
    v, unsafe = clean_text_field("invoice_number", "X" * 150)
    assert len(v) == 100 and unsafe
    assert clean_text_field("supplier_name", "  Verma Electronics  ") == (
        "Verma Electronics",
        False,
    )
    assert normalize_gstin(" 27 aap ") == "27AAP" and normalize_gstin("  ") is None
