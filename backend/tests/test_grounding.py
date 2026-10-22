from datetime import date
from app.services.grounding import is_grounded as g, date_variants

OCR = (
    "Kapoor Enterprises Pvt Ltd GSTIN: 36CRKPD2290B1Z4 Bill To: Nimbus Retail Invoice No: INV-2026-33545 "
    "Dated 21-Jul-26 Total 118,000.00 Terms Net 30 and some more text to pass the length floor"
)


def test_names():
    assert (
        g("supplier_name", "Kapoor Enterprises Ltd", OCR) is True
    )  # suffix differences are fine
    assert g("supplier_name", "Kapoor Enterprises Private Limited", OCR) is True
    assert g("supplier_name", "Kapor Enterprises Ltd", OCR) is False  # the inv_030 typo
    assert g("supplier_name", "M/S Kapoor Enterprises", OCR) is True


def test_ids():
    assert g("supplier_gstin", "36CRKPD2290B1Z4", OCR) is True
    assert g("supplier_gstin", "36CRKPD2290B1ZA", OCR) is False
    assert g("invoice_number", "INV-2026-33545", OCR) is True
    assert g("invoice_number", "inv 2026 33545", OCR) is True  # spacing/case ignored
    assert g("invoice_number", "INV-2026-33546", OCR) is False


def test_dates_in_any_printed_format():
    assert g("invoice_date", "2026-07-21", OCR) is True  # "21-Jul-26"
    assert g("invoice_date", "2026-01-21", OCR) is False  # the inv_038 month misread
    for text in (
        "Date: 21/07/2026 foo bar baz qux",
        "Dated 21 July 2026 foo bar baz",
        "Invoice Date 2026-07-21 padding",
    ):
        assert (
            g(
                "invoice_date",
                date(2026, 7, 21),
                text + " " * 0 + " padding padding padding",
            )
            is True
        ), text
    assert "21JUL26" in date_variants(
        date(2026, 7, 21)
    ) and "21072026" in date_variants(date(2026, 7, 21))


def test_cannot_verify_returns_none():
    assert g("supplier_name", "Kapoor", "") is None  # no OCR text at all
    assert g("supplier_name", "Kapoor", "short") is None  # too thin to judge
    assert (
        g("supplier_name", None, OCR) is None and g("supplier_name", "Ab", OCR) is None
    )
    assert g("payment_terms", "Net 30", OCR) is None  # field not grounded
