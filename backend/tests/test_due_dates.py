from datetime import date
from decimal import Decimal as D
from app.services.due_dates import parse_terms_days, compute_due_date
from app.services.reminder_text import format_inr, build_reminder


def test_terms():
    assert parse_terms_days("Net 30") == 30
    assert parse_terms_days("45 days") == 45
    assert parse_terms_days("2/10 net 30") == 30
    assert parse_terms_days("Due on receipt") == 0
    assert parse_terms_days("COD") == 0
    assert parse_terms_days("Payment code X") is None
    assert parse_terms_days(None) is None and parse_terms_days("as agreed") is None


def test_due_date():
    assert compute_due_date(date(2026, 9, 12), "Net 30") == (date(2026, 10, 12), False)
    assert compute_due_date(date(2026, 9, 12), None) == (date(2026, 10, 12), True)
    assert compute_due_date(None, "Net 30") == (None, True)


def test_inr_and_text():
    assert format_inr(D("23600")) == "INR 23,600.00"
    assert format_inr(D("1234567.5")) == "INR 12,34,567.50"
    assert format_inr(D("999")) == "INR 999.00"
    s, b = build_reminder(
        "overdue",
        "Verma",
        "INV-1",
        date(2026, 9, 1),
        D("23600"),
        date(2026, 10, 1),
        True,
        8,
    )
    assert "Overdue" in s and "INV-1" in s and "8 day" in b and "assumed" in b
