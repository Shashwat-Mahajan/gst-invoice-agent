from datetime import date
from decimal import Decimal

from app.services.duplicate_rules import is_near_duplicate


def inv(gstin=None, name=None, number=None, d=None, total=None):
    return {
        "supplier_gstin": gstin,
        "supplier_name": name,
        "invoice_number": number,
        "invoice_date": d,
        "total_amount": Decimal(total) if total is not None else None,
    }


G = "27CBKVR4662N1ZH"
D1, D2 = date(2026, 7, 28), date(2026, 8, 3)


def test_ocr_slip_in_number_with_same_total_is_duplicate():
    assert is_near_duplicate(
        inv(G, "Patel", "S1/2958", D1, "142987.60"),
        inv(G, "Patel", "SI/2958", D1, "142987.60"),
    )


def test_same_number_corrected_total_is_duplicate():
    assert is_near_duplicate(
        inv(G, "Patel", "SI/2958", D1, "142987.60"),
        inv(G, "Patel", "SI/2958", D1, "143000.00"),
    )


def test_retyped_number_same_total_and_date_is_duplicate():
    assert is_near_duplicate(
        inv(G, "Patel", "INV-001", D1, "5000.00"),
        inv(G, "Patel", "2026/77", D1, "5000.00"),
    )


def test_same_name_different_gstin_is_not_duplicate():
    # the benchmark's inv_061 vs inv_012 false flag
    assert not is_near_duplicate(
        inv("27MELHB2953R1Z3", "Nair Textiles Pvt Ltd", "018968", D1, "52167.54"),
        inv(
            "19PSUNT5042G1ZT",
            "Nair Textiles Pvt Ltd",
            "GST/26-27/44919",
            D2,
            "313247.09",
        ),
    )


def test_different_suppliers_same_total_and_date_is_not_duplicate():
    assert not is_near_duplicate(
        inv("27MELHB2953R1Z3", None, "A-1", D1, "100.00"),
        inv("19PSUNT5042G1ZT", None, "B-9", D1, "100.00"),
    )


def test_consecutive_invoice_numbers_with_different_totals_are_not_duplicates():
    assert not is_near_duplicate(
        inv(G, "Patel", "A-1361", D1, "1000.00"),
        inv(G, "Patel", "A-1362", D2, "2500.00"),
    )


def test_missing_gstin_falls_back_to_exact_name():
    assert is_near_duplicate(
        inv(None, "Acme Traders", "A-1", D1, "100.00"),
        inv(G, "Acme  Traders.", "B-9", D1, "100.00"),
    )


def test_no_identity_on_either_side_is_not_duplicate():
    assert not is_near_duplicate(
        inv(None, None, "A-1", D1, "100.00"),
        inv(None, None, "A-1", D1, "100.00"),
    )
