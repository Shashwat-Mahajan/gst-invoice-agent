from datetime import date
from decimal import Decimal as D
from app.services.bank_parser import parse_bank_csv
from app.services.reconciliation_matching import InvoiceLite, match_all

HDFC = b"""HDFC BANK LTD,,,,,,
Account Statement,,,,,,
Date,Narration,Chq./Ref.No.,Value Dt,Withdrawal Amt.,Deposit Amt.,Closing Balance
05/09/26,NEFT-HDFC0001234-ACME TRADERS PVT LT-INV-2026-014,N123,05/09/26,"1,18,000.00",,"5,00,000.00"
09/09/26,UPI-RAHUL STORES-9876@ybl,U555,09/09/26,"2,500.00",,"4,97,500.00"
12/09/26,NEFT-GLOBEX SUPPLIES-PAYMENT,N124,12/09/26,"90,000.00",,"4,07,500.00"
15/09/26,NEFT CR-CUSTOMER X,N125,15/09/26,,"50,000.00","4,57,500.00"
STATEMENT SUMMARY,,,,,,
"""
SINGLE = b"""Txn Date;Description;Amount;Dr/Cr
2026-09-05;Cheque 000123 Beta Metals;5000.50;DR
2026-09-06;Salary credit;100000;CR
"""


def test_parse_hdfc():
    r = parse_bank_csv(HDFC)
    assert len(r.txns) == 4
    assert r.txns[0].debit == D("118000.00") and r.txns[3].credit == D("50000.00")
    assert r.txns[0].row_number == 4


def test_parse_single_amount():
    r = parse_bank_csv(SINGLE)
    assert [t.debit for t in r.txns] == [D("5000.50"), D("0")]
    assert r.txns[1].credit == D("100000")


def test_no_header():
    assert parse_bank_csv(b"a,b\n1,2\n").warnings


def test_matching():
    txns = parse_bank_csv(HDFC).txns
    invs = [
        InvoiceLite(
            "i1", "Acme Traders Pvt Ltd", "INV-2026-014", date(2026, 8, 20), D("118000")
        ),
        InvoiceLite(
            "i2", "Globex Supplies", "G-77", date(2026, 9, 1), D("100000")
        ),  # 10% TDS-ish
        InvoiceLite(
            "i3", "Acme Traders Pvt Ltd", "INV-2026-099", date(2026, 8, 25), D("118000")
        ),  # same amount, no inv no
        InvoiceLite("i4", "Unrelated Co", "X-1", date(2026, 9, 1), D("777")),
    ]
    m = {c.invoice_id: c for c in match_all(invs, txns)}
    assert m["i1"].band == "suggested" and m["i1"].txn_row == 4
    assert "i3" not in m  # one-to-one: txn already taken by i1
    assert m["i2"].amount_kind == "tds_adjusted" and m["i2"].band == "possible"
    assert "i4" not in m


def test_payment_before_invoice_rejected():
    txns = parse_bank_csv(HDFC).txns
    inv = InvoiceLite(
        "i", "Acme Traders", "INV-2026-014", date(2026, 9, 10), D("118000")
    )
    assert match_all([inv], txns) == []
