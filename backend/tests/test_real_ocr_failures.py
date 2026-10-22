"""Regression tests from REAL PaddleOCR output of six benchmark invoices the heuristic extractor used to get wrong
(clean/mild images). Expected values are the ground truth for each invoice."""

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

TAIL = [
    "Bank: X A/c No: 1 IFSC: ICIC0004321",
    "Subject to local jurisdiction. This is a computer generated invoice.",
]
BUYER = "27LENBC8779D1ZM"

# inv_082 (L2): "Total Amount." with a trailing period
INV_082 = [
    "Shah Plastics Private Limited",
    "TAX InVOICE",
    "157, Ring Road, Mumbai, Maharashtra",
    "GST No. 27UBRUG6965D1ZG",
    "Ph: 9278221407 Email: accounts@ shah.in",
    "Bill No.",
    "GST/26-27/39022",
    "Bill To:",
    "Date of Issue..",
    "09-Apr-2026",
    "Nimbus Retail P vt Ltd",
    " Nagpur, Maharashtra",
    f"GST No. {BUYER}",
    "Sr",
    "Description",
    "HSN",
    "Qty",
    "Rate",
    "Amount",
    "1",
    "Packing Tape 48mm",
    "3919",
    "8",
    "103.53",
    "828.24",
    "2",
    "Copper Wire 2.5mm (100m)",
    "7408",
    "16",
    "2,350.18",
    "37,602.88",
    "3",
    " P rinter Toner Cartridge",
    "8443",
    "38",
    "4,038.31",
    "1,53,455.78",
    "Taxable Value",
    "1,91,886.90",
    "CGST (9%)",
    "17,269.82",
    "SGST (9%)",
    "17,269.82",
    "Total Amount.",
    "2,26,426.54",
] + TAIL

# inv_012 (L4): "Taxable Value." and the SGST amount printed BEFORE its label
INV_012 = [
    "Chopra Hardware Pvt Ltd",
    "Tax Invoice",
    "46, Ring Road, Nagpur, Maharashtra",
    "GSTIN/UIN 27RPVGN8099N1ZI",
    "Ph: 9153921577 Email: accounts@ chopra.in",
    " Invoice No.",
    "GST/26-27/19343",
    "Bill To:",
    "Dated",
    "15-Sep-26",
    "Nimbus Retail P vt Ltd.",
    "Mode/Terms of Payment",
    "Due on receipt",
    "Nagpur, Maharashtra",
    f"GSTIN/UIN {BUYER}",
    "Description",
    "HSN",
    "Sr",
    "Qty",
    "Rate",
    "Amount",
    "O ffice Chair",
    "9401",
    "1",
    "7",
    "7,281.16",
    "50,968.12",
    "Taxable Value.",
    "50,968.12",
    "Output CGST",
    "7,135.54",
    "7,135.54",
    "Output SGST",
    "Total",
    "65,239.20",
] + TAIL

# inv_094 (L2): the IGST amount printed BEFORE its label; GSTIN split by a space
INV_094 = [
    "Reddy Enterprises & Co.",
    "TAX InVOICE",
    "44, Ring Road, Chennai, Tamil Nadu",
    "GST No. 33MCVVJ 1228A1ZC",
    "Ph: 9982277976 Email: accounts@ reddy.in",
    "Bill No.",
    "INV-2026-25920",
    "Bill To:",
    "Date of Issue",
    "13-Sep-2026",
    "Nimbus Retail P vt Ltd.",
    "Terms",
    "Due on receipt",
    "Nagpur, Maharashtra.",
    f"GST No. {BUYER}",
    "Sr",
    "Description",
    "HSN",
    "Qty",
    "Rate",
    "Amount",
    "1",
    "Copper Wire 2.5mm (100m)",
    "7408",
    "22",
    "2,121.19",
    "46,666.18",
    "2",
    "Office Chair",
    "9401",
    "3",
    "8,140.26",
    "24,420.78",
    "Taxable Value",
    "71,086.96",
    "12,795.65",
    "IGST (18%)",
    "Total Amount",
    "83,882.61",
] + TAIL

# inv_041 (L1): "Grand Total." with a trailing period; buyer GSTIN split by spaces
INV_041 = [
    "Desai Logistics Ltd",
    "TAX InVOICE",
    "217, MIDc Road, New Delhi, Delhi",
    "GSTIN: 07NEWCK9157N1ZS",
    "Ph: 9645127678 Email: accounts@ desai.in",
    " Invoice No:",
    "SI/16751",
    "Bill To:",
    "Invoice Date:",
    "19/09/2026",
    "Nimbus Retail P vt Ltd",
    "Payment Terms:",
    "Net 30",
    "Nagpur, Maharashtra",
    "GSTIN: 27LE NBC 8779D1ZM",
    "Sr",
    "Description",
    "HSN",
    "Qty",
    "Rate",
    "Amount",
    "1",
    "Plastic Container 20L",
    "3923",
    "24",
    "155.97",
    "3,743.28",
    "2",
    "Safety Helmet",
    "6506",
    "24",
    "281.20",
    "6,748.80",
    "Sub Total",
    "1,19,259.68",
    "IGST @ 28%",
    "33,392.71",
    "Grand Total.",
    "1,52,652.39",
] + TAIL

# inv_083 (L3): the leading digit of the GSTIN read as the letter "O", and spaces inside it
INV_083 = [
    "Singh Agencies Private Limited",
    "INVOICE",
    "178, Industrial Estate, New Delhi, Delhi",
    "GSTIN/UIN O7KVJ TD2221P 1Z2",
    "Ph: 9588225728Email: accounts@ singh.in",
    "Inv #",
    "INV-2026-36350",
    "Bill To:",
    "Dated",
    "15 September 2026",
    "Nimbus Retail P vt Ltd.",
    "Terms",
    "30 days from invoice date.",
    "Nagpur, Maharashtra.",
    f"GSTIN/UIN {BUYER}",
    "Sr",
    "Description",
    "HSN",
    "Qty",
    "Rate",
    "Amount",
    "1",
    "Laptop Bag",
    "4202",
    "26",
    "1,983.08",
    "51,560.08",
    "Subtotal",
    "2,06,500.23",
    "IGST 12%",
    "24,780.03",
    "TOTAL",
    "2,31,280.26",
] + TAIL

# inv_044 (L4, mild scan): labels come out before values ("Invoice No." "Bill To:" "INV-2026-33545")
INV_044 = [
    "Reddy Industries Pvt Ltd",
    "Tax Invoice",
    "153,MIDC Road, Hyderabad,Telangana",
    "GSTIN/UIN 36KSESR0086C1ZG",
    "Ph9778556450 Email: accounts@reddy.in",
    "Invoice No.",
    "Bill To:",
    "INV-2026-33545",
    "Dated",
    "Nimbus Retail Pvt Ltd",
    "26-May-26",
    "Nagpur, Maharashtra",
    f"GSTIN/UIN{BUYER}",
    "S",
    "Description",
    "HSN",
    "Qty",
    "Rate",
    "Amount",
    "1",
    "Lubricant Oil 5L",
    "2710",
    "19",
    "1,011.47",
    "19,217.93",
    "Taxable Value",
    "88,328.29",
    "Output IGST",
    "10,599.39",
    "Total",
    "98,927.68",
] + TAIL

CASES = {
    "inv_082": (
        INV_082,
        dict(
            supplier_gstin="27UBRUG6965D1ZG",
            invoice_number="GST/26-27/39022",
            subtotal_amount="191886.90",
            cgst_amount="17269.82",
            sgst_amount="17269.82",
            total_amount="226426.54",
        ),
    ),
    "inv_012": (
        INV_012,
        dict(
            supplier_gstin="27RPVGN8099N1ZI",
            invoice_number="GST/26-27/19343",
            subtotal_amount="50968.12",
            cgst_amount="7135.54",
            sgst_amount="7135.54",
            total_amount="65239.20",
        ),
    ),
    "inv_094": (
        INV_094,
        dict(
            supplier_gstin="33MCVVJ1228A1ZC",
            invoice_number="INV-2026-25920",
            subtotal_amount="71086.96",
            igst_amount="12795.65",
            total_amount="83882.61",
        ),
    ),
    "inv_041": (
        INV_041,
        dict(
            supplier_gstin="07NEWCK9157N1ZS",
            invoice_number="SI/16751",
            subtotal_amount="119259.68",
            igst_amount="33392.71",
            total_amount="152652.39",
        ),
    ),
    "inv_083": (
        INV_083,
        dict(
            supplier_gstin="07KVJTD2221P1Z2",
            invoice_number="INV-2026-36350",
            subtotal_amount="206500.23",
            igst_amount="24780.03",
            total_amount="231280.26",
        ),
    ),
    "inv_044": (
        INV_044,
        dict(
            supplier_gstin="36KSESR0086C1ZG",
            invoice_number="INV-2026-33545",
            subtotal_amount="88328.29",
            igst_amount="10599.39",
            total_amount="98927.68",
        ),
    ),
}


def check(name):
    lines, want = CASES[name]
    e = _heuristic_extract([(t, 0.97) for t in lines])
    got = {k: v["value"] for k, v in e.items() if k != "buyer_gstins"}
    for field, value in want.items():
        assert (
            got.get(field) == value
        ), f"{name}.{field}: got {got.get(field)!r}, want {value!r}"
    assert got["supplier_gstin"] != BUYER.replace(" ", "")


def test_trailing_period_after_label_inv_082():
    check("inv_082")


def test_trailing_period_and_amount_before_label_inv_012():
    check("inv_012")


def test_amount_before_its_label_inv_094():
    check("inv_094")


def test_grand_total_with_period_inv_041():
    check("inv_041")


def test_gstin_with_letter_o_for_zero_inv_083():
    check("inv_083")


def test_label_column_before_value_column_inv_044():
    check("inv_044")


def test_gstin_repair_never_accepts_a_value_that_fails_the_checksum():
    # same shape as inv_083 but with a wrong check character: nothing may be invented
    e = _heuristic_extract(
        [
            (t, 0.9)
            for t in [
                "Supplier",
                "GSTIN/UIN O7KVJTD2221P1Z9",
                "Bill To:",
                f"GSTIN/UIN {BUYER}",
            ]
        ]
    )
    assert "supplier_gstin" not in e


def test_amount_before_label_never_reuses_a_number_another_field_took():
    e = _heuristic_extract(
        [(t, 0.9) for t in ["Taxable Value", "100.00", "IGST (18%)", "Total", "118.00"]]
    )
    assert (
        e["subtotal_amount"]["value"] == "100.00" and "igst_amount" not in e
    )  # 100.00 already belongs to the subtotal


def test_invoice_number_skips_years_dates_phones_and_gstins():
    for tail in (
        "Dated 15 September 2026",
        "Ph: 9370578414",
        "11-May-26 Net 30",
        "27LENBC8779D1ZM",
    ):
        e = _heuristic_extract(
            [(t, 0.9) for t in ["Invoice No.", "Bill To:"] + tail.split(" ")]
        )
        assert "invoice_number" not in e, tail
