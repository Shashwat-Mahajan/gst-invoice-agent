"""Deterministic reminder text (no LLM): predictable, testable, free."""

from datetime import date
from decimal import Decimal


def format_inr(amount: Decimal | None) -> str:
    if amount is None:
        return "amount unknown"
    whole, frac = f"{abs(amount):.2f}".split(".")
    if len(whole) > 3:
        head, tail, parts = whole[:-3], whole[-3:], []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return f"INR {whole}.{frac}"


def build_reminder(
    kind: str,
    supplier: str | None,
    invoice_number: str | None,
    invoice_date: date | None,
    total: Decimal | None,
    due_date: date | None,
    due_assumed: bool,
    days_overdue: int | None,
) -> tuple[str, str]:
    who = supplier or "unknown supplier"
    no = invoice_number or "(no invoice number)"
    if kind == "overdue":
        subject = f"Overdue payment: invoice {no} from {who}"
        timing = f"is overdue by {days_overdue} day(s) (due {due_date})"
    else:
        subject = f"Payment due soon: invoice {no} from {who}"
        timing = f"is due on {due_date} (in {-days_overdue} day(s))"
    lines = [
        f"Invoice {no} dated {invoice_date or 'unknown date'} from {who} for {format_inr(total)} {timing}."
    ]
    if due_assumed:
        lines.append(
            "Note: the due date is assumed (default 30-day terms) because payment terms were missing or unclear on the invoice."
        )
    lines.append(
        "No matching bank payment has been confirmed. Please arrange payment, or confirm it was already made so the bank match can be recorded."
    )
    return subject, "\n".join(lines)
