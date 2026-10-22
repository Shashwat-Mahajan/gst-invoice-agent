import sys, types

for _name in ("paddleocr", "pdf2image"):
    try:
        __import__(_name)
    except ImportError:
        m = types.ModuleType(_name)
        m.PaddleOCR = object
        m.convert_from_bytes = lambda *a, **k: []
        sys.modules[_name] = m
from app.services.ocr_extraction import _heuristic_extract


def run(*lines):
    return _heuristic_extract([(t, 0.95) for t in lines])


def vals(e):
    return {k: v["value"] for k, v in e.items() if k != "buyer_gstins"}


def test_l1_sub_total_with_space_is_not_the_total():
    v = vals(
        run(
            "Invoice No: INV-2026-12705",
            "Sub Total 119,259.68",
            "IGST @18% 21,466.74",
            "Grand Total 140,726.42",
        )
    )
    assert (
        v["subtotal_amount"] == "119259.68"
        and v["igst_amount"] == "21466.74"
        and v["total_amount"] == "140726.42"
    )
    assert v["invoice_number"] == "INV-2026-12705"


def test_l2_total_amount_taxable_value_bill_no_and_bracketed_rate():
    v = vals(
        run(
            "Bill No. GST/26-27/0456",
            "Taxable Value 100,000.00",
            "CGST (9%) 9,000.00",
            "SGST (9%) 9,000.00",
            "Total Amount 118,000.00",
        )
    )
    assert (
        v["invoice_number"] == "GST/26-27/0456" and v["subtotal_amount"] == "100000.00"
    )
    assert (
        v["cgst_amount"] == "9000.00"
        and v["sgst_amount"] == "9000.00"
        and v["total_amount"] == "118000.00"
    )


def test_l3_tax_rate_is_not_read_as_the_amount():  # used to return "9"
    v = vals(
        run(
            "Inv # 001026",
            "Subtotal 31,134.62",
            "CGST 9% 2,802.12",
            "SGST 9% 2,802.12",
            "TOTAL 36,738.86",
        )
    )
    assert (
        v["invoice_number"] == "001026"
        and v["cgst_amount"] == "2802.12"
        and v["sgst_amount"] == "2802.12"
    )
    assert v["subtotal_amount"] == "31134.62" and v["total_amount"] == "36738.86"


def test_l4_output_taxes_without_rate():
    v = vals(
        run(
            "Invoice No. SI/1234",
            "Taxable Value 68,273.24",
            "Output IGST 12,289.18",
            "Total 80,562.42",
        )
    )
    assert (
        v["igst_amount"] == "12289.18"
        and v["subtotal_amount"] == "68273.24"
        and v["total_amount"] == "80562.42"
    )


def test_rate_without_amount_is_not_misread_as_amount():
    assert "cgst_amount" not in run("CGST @9%", "SGST @9%", "Total 118.00")


def test_plain_amount_that_looks_like_a_rate_still_parses():
    assert (
        vals(run("CGST 9.00", "Total 118.00"))["cgst_amount"] == "9.00"
    )  # no % sign: it IS the amount


def test_total_qty_and_total_tax_are_not_the_total():
    v = vals(run("Total Qty 12", "Total Tax 1,000.00", "Grand Total 6,000.00"))
    assert v["total_amount"] == "6000.00"


def test_subtotal_variants():
    for label in ("Subtotal", "Sub Total", "Sub-Total", "SUB TOTAL"):
        assert (
            vals(run(f"{label}: 500.00", "Total 590.00"))["subtotal_amount"] == "500.00"
        ), label


def test_invoice_number_never_a_label_word():
    # rotated scan: OCR emits the label column before the value column -> the value is still found, labels are skipped
    e = run(
        "Invoice No. Dated Mode/Terms of Payment",
        "INV-2026-33545 16-Sep-26 Net 15 days",
    )
    assert vals(e)["invoice_number"] == "INV-2026-33545"
    assert "invoice_number" not in run(
        "Invoice No. Bill To: Nimbus Retail"
    )  # no number at all: nothing invented
    assert "invoice_number" not in run(
        "Invoice No. Dated Terms 16-Sep-26 Net 15 days"
    )  # only a date follows
