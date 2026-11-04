from app.services.grounding import is_grounded

PAGE = "Tax Invoice Sample Traders Pvt Ltd GSTIN 27AAPFU0939F1ZV Invoice No SI/2958"


def grounded(printed: str, iso: str):
    return is_grounded("invoice_date", iso, f"{PAGE} Invoice Date: {printed} Payment Terms Net 30")


def test_ordinal_dates_are_grounded():
    for printed, iso in [
        ("18th May 2026", "2026-05-18"),
        ("1st June 2026", "2026-06-01"),
        ("2nd Jul 2026", "2026-07-02"),
        ("3rd Aug 2026", "2026-08-03"),
        ("11th Sep 2026", "2026-09-11"),
        ("22nd Oct 2026", "2026-10-22"),
        ("5th June, 2026", "2026-06-05"),
    ]:
        assert grounded(printed, iso) is True, printed


def test_month_name_first_dates_are_grounded():
    for printed, iso in [
        ("May 18, 2026", "2026-05-18"),
        ("May 18th, 2026", "2026-05-18"),
        ("June 5, 2026", "2026-06-05"),
        ("Jun 05, 26", "2026-06-05"),
    ]:
        assert grounded(printed, iso) is True, printed


def test_previously_accepted_formats_still_grounded():
    for printed in ["18/05/2026", "18-May-2026", "18.05.26", "2026/05/18", "18 May 2026", "18 May 26"]:
        assert grounded(printed, "2026-05-18") is True, printed


def test_wrong_dates_are_not_grounded():
    assert grounded("18th May 2026", "2026-01-18") is False  # wrong month
    assert grounded("18th May 2026", "2026-05-19") is False  # wrong day
    assert grounded("18th May 2026", "2025-05-18") is False  # wrong year
    assert grounded("May 18, 2026", "2026-06-18") is False


def test_day_month_swap_is_not_grounded():
    # printed 05/06/2026 means 5 June; the 6 May reading must not pass
    assert grounded("05/06/2026", "2026-06-05") is True
    assert grounded("05/06/2026", "2026-05-06") is False


def test_numeric_month_first_is_not_accepted():
    # deliberate trade-off: a US-style 05/18/2026 stays in review rather than risking the swap above
    assert grounded("05/18/2026", "2026-05-18") is False