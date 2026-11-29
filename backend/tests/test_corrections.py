from datetime import date
from decimal import Decimal

from app.services.corrections import build_corrections, to_plain


def test_no_changes_gives_no_rows():
    assert build_corrections({}, {}) == []


def test_decimal_and_date_become_strings():
    rows = build_corrections(
        {"total_amount": Decimal("959.50"), "invoice_date": date(2026, 5, 18)},
        {"total_amount": Decimal("969.50"), "invoice_date": date(2026, 5, 19)},
    )
    assert rows == [
        {"field": "invoice_date", "old_value": "2026-05-18", "new_value": "2026-05-19"},
        {"field": "total_amount", "old_value": "959.50", "new_value": "969.50"},
    ]


def test_filling_a_missing_value_is_recorded_with_old_none():
    rows = build_corrections({"supplier_name": None}, {"supplier_name": "Acme"})
    assert rows == [{"field": "supplier_name", "old_value": None, "new_value": "Acme"}]


def test_derived_fields_are_not_corrections():
    before = {
        "supplier_gstin": "A",
        "gstin_checksum_valid": "invalid",
        "status": "needs_review",
    }
    after = {
        "supplier_gstin": "B",
        "gstin_checksum_valid": "valid",
        "status": "reviewed",
    }
    rows = build_corrections(before, after)
    assert [r["field"] for r in rows] == ["supplier_gstin"]


def test_line_items_are_one_row():
    old = [{"description": "x", "amount": Decimal("1.00")}]
    new = [{"description": "x", "amount": Decimal("2.00")}]
    rows = build_corrections({"line_items": old}, {"line_items": new})
    assert len(rows) == 1
    assert rows[0]["field"] == "line_items"
    assert rows[0]["new_value"] == [{"description": "x", "amount": "2.00"}]


def test_to_plain_leaves_plain_values_alone():
    assert to_plain({"a": [1, "b", None]}) == {"a": [1, "b", None]}
