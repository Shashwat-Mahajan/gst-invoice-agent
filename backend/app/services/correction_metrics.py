"""
backend/app/services/correction_metrics.py

Pure logic: turn correction rows and approval events into correction-rate
metrics. No database, no framework, so it is unit-tested directly.

An invoice counts as "acted on" by a human if it has at least one correction
row or an approval event. Its origin is the status it had at its FIRST human
action (needs_review, extracted, ...).

An invoice whose first event is an approval from 'reviewed' but which has no
correction row was corrected before corrections were captured. It is excluded
from every rate and counted in excluded_predating_capture instead.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from typing import Any, Optional


def _day(at: Any) -> date:
    return at.date() if isinstance(at, datetime) else at


def _in_range(at: Any, date_from: Optional[date], date_to: Optional[date]) -> bool:
    d = _day(at)
    if date_from and d < date_from:
        return False
    if date_to and d > date_to:
        return False
    return True


def _rate(n: int, d: int) -> Optional[float]:
    return round(n / d, 4) if d else None


def compute_correction_metrics(
    corrections: list[dict],
    approvals: list[dict],
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
) -> dict:
    """
    corrections: [{invoice_id, field, invoice_status_before, created_at}]
    approvals:   [{invoice_id, status_before, created_at}]
    """
    per_invoice: dict[str, dict] = defaultdict(lambda: {"events": [], "fields": set()})
    field_rows: dict[str, int] = defaultdict(int)

    for c in corrections:
        if not _in_range(c["created_at"], date_from, date_to):
            continue
        rec = per_invoice[c["invoice_id"]]
        rec["events"].append((c["created_at"], c["invoice_status_before"] or ""))
        rec["fields"].add(c["field"])
        field_rows[c["field"]] += 1

    for a in approvals:
        if not _in_range(a["created_at"], date_from, date_to):
            continue
        rec = per_invoice[a["invoice_id"]]
        rec["events"].append((a["created_at"], a.get("status_before") or ""))

    acted = 0
    corrected = 0
    excluded = 0
    by_origin: dict[str, dict] = defaultdict(lambda: {"acted_on": 0, "corrected": 0})
    field_invoices: dict[str, int] = defaultdict(int)

    for rec in per_invoice.values():
        origin = sorted(rec["events"], key=lambda e: e[0])[0][1] or "unknown"
        was_corrected = bool(rec["fields"])
        if origin == "reviewed" and not was_corrected:
            excluded += 1
            continue
        acted += 1
        by_origin[origin]["acted_on"] += 1
        if was_corrected:
            corrected += 1
            by_origin[origin]["corrected"] += 1
            for f in rec["fields"]:
                field_invoices[f] += 1

    return {
        "invoices_acted_on": acted,
        "invoices_corrected": corrected,
        "invoices_confirmed_without_correction": acted - corrected,
        "correction_rate": _rate(corrected, acted),
        "excluded_predating_capture": excluded,
        "by_origin": {
            origin: {
                "acted_on": v["acted_on"],
                "corrected": v["corrected"],
                "correction_rate": _rate(v["corrected"], v["acted_on"]),
            }
            for origin, v in sorted(by_origin.items())
        },
        "by_field": {
            f: {
                "invoices_corrected": field_invoices[f],
                "correction_rows": field_rows[f],
                "rate_of_acted_on": _rate(field_invoices[f], acted),
            }
            for f in sorted(field_invoices)
        },
    }
