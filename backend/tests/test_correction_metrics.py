from datetime import datetime, date

from app.services.correction_metrics import compute_correction_metrics

T1 = datetime(2026, 11, 10, 9, 0)
T2 = datetime(2026, 11, 10, 10, 0)
T3 = datetime(2026, 11, 12, 9, 0)


def corr(inv, field, status, at=T1):
    return {
        "invoice_id": inv,
        "field": field,
        "invoice_status_before": status,
        "created_at": at,
    }


def appr(inv, status, at=T2):
    return {"invoice_id": inv, "status_before": status, "created_at": at}


def test_empty_input_gives_none_rates():
    m = compute_correction_metrics([], [])
    assert m["invoices_acted_on"] == 0
    assert m["correction_rate"] is None
    assert m["by_origin"] == {}


def test_confirmed_and_corrected_split_by_origin():
    corrections = [corr("a", "supplier_gstin", "needs_review")]
    approvals = [
        appr("a", "reviewed"),  # a: corrected, then approved
        appr("b", "needs_review"),  # b: confirmed as-is
        appr("c", "extracted"),  # c: auto-accepted, confirmed
    ]
    m = compute_correction_metrics(corrections, approvals)
    assert m["invoices_acted_on"] == 3
    assert m["invoices_corrected"] == 1
    assert m["invoices_confirmed_without_correction"] == 2
    assert m["by_origin"]["needs_review"] == {
        "acted_on": 2,
        "corrected": 1,
        "correction_rate": 0.5,
    }
    assert m["by_origin"]["extracted"]["corrected"] == 0


def test_correction_on_extracted_invoice_is_a_silent_error_signal():
    m = compute_correction_metrics([corr("x", "total_amount", "extracted")], [])
    assert m["by_origin"]["extracted"] == {
        "acted_on": 1,
        "corrected": 1,
        "correction_rate": 1.0,
    }


def test_approval_from_reviewed_without_correction_row_is_excluded():
    m = compute_correction_metrics([], [appr("old", "reviewed")])
    assert m["invoices_acted_on"] == 0
    assert m["excluded_predating_capture"] == 1


def test_per_field_counts_invoices_not_rows():
    corrections = [
        corr("a", "invoice_number", "needs_review", T1),
        corr("a", "invoice_number", "reviewed", T2),  # same field edited twice
        corr("a", "total_amount", "reviewed", T2),
        corr("b", "invoice_number", "needs_review", T1),
    ]
    m = compute_correction_metrics(corrections, [])
    assert m["invoices_acted_on"] == 2
    assert m["by_field"]["invoice_number"]["invoices_corrected"] == 2
    assert m["by_field"]["invoice_number"]["correction_rows"] == 3
    assert m["by_field"]["invoice_number"]["rate_of_acted_on"] == 1.0
    assert m["by_field"]["total_amount"]["rate_of_acted_on"] == 0.5


def test_date_range_is_inclusive_and_filters_events():
    corrections = [corr("a", "supplier_name", "needs_review", T1)]
    approvals = [appr("b", "extracted", T3)]
    m = compute_correction_metrics(
        corrections, approvals, date_from=date(2026, 11, 11), date_to=date(2026, 11, 12)
    )
    assert m["invoices_acted_on"] == 1
    assert "extracted" in m["by_origin"]
    assert m["invoices_corrected"] == 0
