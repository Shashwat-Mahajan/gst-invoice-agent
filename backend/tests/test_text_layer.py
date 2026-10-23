from app.services.ocr_extraction import _heuristic_extract
from app.services.text_layer import find_invoice_date

# the exact text layers printed from seed-7 inv_064 and inv_082
INV_064 = """Desai Hardware LLP
27, Industrial Estate, Nagpur, Maharashtra
GSTIN/UIN 27AMTRT1168D1ZJ
Ph: 9368927314   Email: accounts@desai.in
Tax Invoice
Bill To:
Nimbus Retail Pvt Ltd
Nagpur, Maharashtra
GSTIN/UIN 27LENBC8779D1ZM
Invoice No.
SI/93663
Dated
02-Jun-26
Mode/Terms of Payment
Net 15 days
Sr
Description
HSN
Qty
Rate
Amount
1
Laptop Bag
4202
32
1,870.31
59,849.92
Taxable Value
3,59,984.77
Output CGST
32,398.63
Output SGST
32,398.63
Total
4,24,782.03""".splitlines()

INV_082 = """Singh Agencies LLP
213, Industrial Estate, Mumbai, Maharashtra
GST No. 27JDSPS3109U1Z7
Ph: 9897063427   Email: accounts@singh.in
TAX INVOICE
Bill To:
Nimbus Retail Pvt Ltd
Nagpur, Maharashtra
GST No. 27LENBC8779D1ZM
Bill No.
SI/1089
Date of Issue
01-Jul-2026
Taxable Value
2,04,130.01
CGST (2.5%)
5,103.25
SGST (2.5%)
5,103.25
Total Amount
2,14,336.51""".splitlines()


def lines(text):
    return [(ln, 1.0) for ln in text]


def test_inv_064_exact_extraction():
    e = _heuristic_extract(lines(INV_064), exact=True)
    assert e["supplier_gstin"]["value"] == "27AMTRT1168D1ZJ"
    assert "27LENBC8779D1ZM" in e["buyer_gstins"]["value"]
    assert e["invoice_number"]["value"] == "SI/93663"
    assert e["invoice_date"]["value"] == "2026-06-02"
    assert e["subtotal_amount"]["value"] == "359984.77"
    assert e["cgst_amount"]["value"] == "32398.63"
    assert e["sgst_amount"]["value"] == "32398.63"
    assert e["total_amount"]["value"] == "424782.03"
    assert e["total_amount"]["confidence"] == 0.99
    assert e["invoice_number"]["confidence"] == 0.99


def test_inv_082_exact_extraction():
    e = _heuristic_extract(lines(INV_082), exact=True)
    assert e["invoice_number"]["value"] == "SI/1089"
    assert e["invoice_date"]["value"] == "2026-07-01"
    assert e["subtotal_amount"]["value"] == "204130.01"
    assert e["cgst_amount"]["value"] == "5103.25"
    assert e["total_amount"]["value"] == "214336.51"
    assert e["total_amount"]["confidence"] == 0.99


def test_amounts_that_do_not_reconcile_keep_low_confidence():
    bad = [ln.replace("4,24,782.03", "4,24,999.99") for ln in INV_064]
    e = _heuristic_extract(lines(bad), exact=True)
    assert e["total_amount"]["confidence"] == 0.5
    assert e["subtotal_amount"]["confidence"] == 0.5


def test_ocr_path_is_unchanged():
    e = _heuristic_extract(lines(INV_064))  # exact defaults to False
    assert "invoice_date" not in e
    assert e["invoice_number"]["confidence"] == 0.5
    assert e["total_amount"]["confidence"] == 0.5


def test_find_invoice_date_formats():
    assert find_invoice_date("Invoice Date: 28/07/2026 Payment") == "2026-07-28"
    assert find_invoice_date("Dated 02-Jun-26 Mode") == "2026-06-02"
    assert find_invoice_date("Date of Issue 01-Jul-2026") == "2026-07-01"
    assert find_invoice_date("Invoice Date 2026-07-28") == "2026-07-28"


def test_due_date_is_skipped():
    assert (
        find_invoice_date("Due Date: 15/08/2026 Invoice Date: 28/07/2026")
        == "2026-07-28"
    )


def test_no_or_invalid_date_gives_none():
    assert find_invoice_date("no dates here") is None
    assert find_invoice_date("Invoice Date: 31/02/2026") is None
