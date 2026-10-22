"""Invoice <-> bank transaction matching (Phase 4). Pure functions.

Produces *suggestions only*. Nothing here marks an invoice paid; a human confirms
(brief constraint). Name similarity alone never creates a match.
"""

from __future__ import annotations
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.services.bank_parser import BankTxn

W_AMOUNT, W_INVNO, W_NAME, W_DATE = (
    Decimal("0.45"),
    Decimal("0.30"),
    Decimal("0.20"),
    Decimal("0.05"),
)
SUGGEST_THRESHOLD = Decimal("0.70")  # "suggested"
POSSIBLE_THRESHOLD = Decimal("0.45")  # "possible" -> goes to human review
TDS_TOLERANCE = Decimal("0.11")  # payer may deduct TDS (<=10%) + small bank charges
MAX_DAYS_AFTER_INVOICE = 120

_LEGAL = {
    "pvt",
    "private",
    "ltd",
    "limited",
    "llp",
    "inc",
    "co",
    "corp",
    "company",
    "the",
    "and",
    "of",
    "m",
    "s",
    "ms",
}


@dataclass
class InvoiceLite:
    id: str
    supplier_name: str | None
    invoice_number: str | None
    invoice_date: date | None
    total_amount: Decimal | None


@dataclass
class MatchCandidate:
    invoice_id: str
    txn_row: int
    score: Decimal
    band: str  # "suggested" | "possible"
    amount_kind: str  # "exact" | "tds_adjusted"
    reasons: list[str]


def _tokens(s: str) -> list[str]:
    return [
        t
        for t in re.findall(r"[a-z0-9]+", (s or "").lower())
        if t not in _LEGAL and len(t) > 1
    ]


def name_similarity(supplier: str | None, narration: str) -> Decimal:
    st, nt = _tokens(supplier or ""), _tokens(narration)
    if not st or not nt:
        return Decimal("0")
    hit = 0
    for s in st:
        # banks truncate narration, so allow a >=4 char prefix match either way
        if any(
            s == n
            or (len(n) >= 4 and s.startswith(n))
            or (len(s) >= 4 and n.startswith(s))
            for n in nt
        ):
            hit += 1
    return Decimal(hit) / Decimal(len(st))


def invoice_number_in_narration(inv_no: str | None, narration: str) -> bool:
    a = re.sub(r"[^A-Z0-9]", "", (inv_no or "").upper())
    b = re.sub(r"[^A-Z0-9]", "", narration.upper())
    return len(a) >= 3 and a in b


def _amount_kind(total: Decimal, paid: Decimal) -> str | None:
    if paid == total:
        return "exact"
    if total > 0 and paid < total and (total - paid) / total <= TDS_TOLERANCE:
        return "tds_adjusted"
    return None


def score_pair(inv: InvoiceLite, txn: BankTxn) -> MatchCandidate | None:
    if txn.debit <= 0 or not inv.total_amount or inv.total_amount <= 0:
        return None
    if inv.invoice_date and txn.txn_date < inv.invoice_date:
        return None  # payment cannot precede invoice
    if (
        inv.invoice_date
        and (txn.txn_date - inv.invoice_date).days > MAX_DAYS_AFTER_INVOICE * 3
    ):
        return None
    kind = _amount_kind(inv.total_amount, txn.debit)
    invno = invoice_number_in_narration(inv.invoice_number, txn.narration)
    if kind is None and not invno:
        return None  # need an amount or invoice-number anchor
    score, reasons = Decimal("0"), []
    if kind == "exact":
        score += W_AMOUNT
        reasons.append("amount matches exactly")
    elif kind == "tds_adjusted":
        score += W_AMOUNT / 2
        reasons.append("amount within TDS/charges tolerance")
    if invno:
        score += W_INVNO
        reasons.append("invoice number found in narration")
    sim = name_similarity(inv.supplier_name, txn.narration)
    if sim > 0:
        score += W_NAME * sim
        reasons.append(f"supplier name {int(sim*100)}% in narration")
    if inv.invoice_date:
        days = (txn.txn_date - inv.invoice_date).days
        if days <= MAX_DAYS_AFTER_INVOICE:
            score += W_DATE
            reasons.append(f"paid {days}d after invoice")
    if score < POSSIBLE_THRESHOLD:
        return None
    band = "suggested" if score >= SUGGEST_THRESHOLD else "possible"
    return MatchCandidate(
        inv.id,
        txn.row_number,
        score.quantize(Decimal("0.01")),
        band,
        kind or "none",
        reasons,
    )


def match_all(
    invoices: list[InvoiceLite],
    txns: list[BankTxn],
    excluded: set[tuple[str, int]] | None = None,
) -> list[MatchCandidate]:
    """One-to-one greedy assignment, best score first.
    `excluded` = {(invoice_id, txn_row)} pairs a human already rejected."""
    excluded = excluded or set()
    cands = [
        c
        for inv in invoices
        for t in txns
        if (inv.id, t.row_number) not in excluded and (c := score_pair(inv, t))
    ]
    cands.sort(key=lambda c: c.score, reverse=True)
    used_inv, used_txn, out = set(), set(), []
    for c in cands:
        if c.invoice_id in used_inv or c.txn_row in used_txn:
            continue
        used_inv.add(c.invoice_id)
        used_txn.add(c.txn_row)
        out.append(c)
    return out
