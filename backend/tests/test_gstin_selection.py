import sys, types

for _name in (
    "paddleocr",
    "pdf2image",
):  # heavy OCR deps are not needed to test the regex logic
    try:
        __import__(_name)
    except ImportError:
        m = types.ModuleType(_name)
        m.PaddleOCR = object
        m.convert_from_bytes = lambda *a, **k: []
        sys.modules[_name] = m
from app.services.ocr_extraction import _heuristic_extract

SUP, BUY = "07LPHJF1771N1ZO", "27LENBC8779D1ZM"


def run(lines):
    return _heuristic_extract([(t, 0.95) for t in lines])


def test_supplier_chosen_before_bill_to():
    e = run(
        [
            "Shah Industries Ltd",
            f"GSTIN: {SUP}",
            "Bill To:",
            "Nimbus Retail Pvt Ltd",
            f"GSTIN: {BUY}",
            "Total 100.00",
        ]
    )
    assert e["supplier_gstin"]["value"] == SUP and e["buyer_gstins"]["value"] == [BUY]


def test_garbled_supplier_gstin_is_repaired_when_checksum_confirms_it():  # the inv_009 failure, now recovered
    e = run(
        [
            "Shah Industries Ltd",
            "GSTIN: 07LPHJF177lN1ZO",
            "Bill To:",
            "Nimbus Retail",
            f"GSTIN: {BUY}",
        ]
    )
    assert e["supplier_gstin"]["value"] == SUP and e["buyer_gstins"]["value"] == [
        BUY
    ]  # "l" -> "1", checksum valid


def test_unrepairable_garbled_gstin_never_falls_back_to_buyer():
    e = run(
        [
            "Shah Industries Ltd",
            "GSTIN: 07LPHJF177lN1ZX",
            "Bill To:",
            "Nimbus Retail",
            f"GSTIN: {BUY}",
        ]
    )
    assert "supplier_gstin" not in e and e["buyer_gstins"]["value"] == [
        BUY
    ]  # checksum fails: leave it to the LLM


def test_spurious_space_in_supplier_gstin_recovered():
    e = run(["Shah Industries", "GSTIN: 07LPHJ F1771N1ZO", "Bill To:", f"GSTIN: {BUY}"])
    assert e["supplier_gstin"]["value"] == SUP


def test_single_gstin_without_marker_still_used():
    assert (
        run(["Shah Industries", f"GSTIN/UIN {SUP}", "Total 5.00"])["supplier_gstin"][
            "value"
        ]
        == SUP
    )


def test_marker_variants():
    for marker in ("BILL TO", "Billed To", "Buyer (Bill to)", "Consignee", "Ship To"):
        e = run(["Supplier", f"GSTIN {SUP}", marker, f"GSTIN {BUY}"])
        assert e["supplier_gstin"]["value"] == SUP, marker


def test_other_fields_unchanged():
    e = run(
        [
            "Invoice No: INV-001",
            "Subtotal 1,000.00",
            "CGST 90.00",
            "SGST 90.00",
            "Grand Total 1,180.00",
        ]
    )
    assert (
        e["invoice_number"]["value"] == "INV-001"
        and e["subtotal_amount"]["value"] == "1000.00"
    )
    assert (
        e["total_amount"]["value"] == "1180.00" and e["cgst_amount"]["value"] == "90.00"
    )
