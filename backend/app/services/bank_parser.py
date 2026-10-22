"""Bank statement CSV parser (Phase 4). Pure functions, no DB/framework imports.

Instead of one parser per bank, we auto-detect the header row and map columns by
synonym. Handles: preamble lines before the header, footer/summary lines,
split Debit/Credit columns OR single Amount + Dr/Cr column, Indian number
formatting (1,23,456.00), and common Indian date formats.
"""

from __future__ import annotations
import csv, io, re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

DATE_FORMATS = [
    "%d/%m/%Y",
    "%d/%m/%y",
    "%d-%m-%Y",
    "%d-%m-%y",
    "%d-%b-%Y",
    "%d %b %Y",
    "%d-%b-%y",
    "%Y-%m-%d",
    "%d.%m.%Y",
]

SYNONYMS = {
    "date": [
        "date",
        "txn date",
        "transaction date",
        "value date",
        "tran date",
        "posting date",
    ],
    "narration": [
        "narration",
        "description",
        "particulars",
        "transaction remarks",
        "transaction description",
        "remarks",
        "details",
    ],
    "ref": [
        "chq/ref no",
        "chq./ref.no.",
        "ref no",
        "reference no",
        "cheque no",
        "chq no",
        "utr",
        "ref/cheque no",
        "chq/ref number",
        "reference",
    ],
    "debit": [
        "withdrawal amt",
        "withdrawal amount",
        "withdrawal",
        "debit",
        "debit amount",
        "dr amount",
        "withdrawals",
        "debit(dr)",
    ],
    "credit": [
        "deposit amt",
        "deposit amount",
        "deposit",
        "credit",
        "credit amount",
        "cr amount",
        "deposits",
        "credit(cr)",
    ],
    "amount": ["amount", "txn amount", "transaction amount"],
    "drcr": ["dr/cr", "cr/dr", "type", "txn type", "transaction type"],
    "balance": ["closing balance", "balance", "running balance", "available balance"],
}


@dataclass
class BankTxn:
    txn_date: date
    narration: str
    debit: Decimal  # money out (paid to supplier)
    credit: Decimal  # money in
    ref: str = ""
    balance: Decimal | None = None
    row_number: int = 0  # 1-based line in source file, for traceability


@dataclass
class ParseResult:
    txns: list[BankTxn] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _norm(s: str) -> str:
    # lowercase, drop dots ("Withdrawal Amt." == "withdrawal amt"), collapse spaces
    return re.sub(r"\s+", " ", (s or "").replace(".", "").strip().lower())


def _map_header(row: list[str]) -> dict[str, int] | None:
    mapping: dict[str, int] = {}
    for idx, cell in enumerate(row):
        n = _norm(cell)
        for key, syns in SYNONYMS.items():
            if key not in mapping and n in [_norm(x) for x in syns]:
                mapping[key] = idx
    has_amount = ("debit" in mapping or "credit" in mapping) or "amount" in mapping
    return mapping if "date" in mapping and has_amount else None


def parse_amount(s: str) -> Decimal:
    s = (s or "").strip().replace(",", "").replace("₹", "").replace("INR", "").strip()
    if not s or s in {"-", "--"}:
        return Decimal("0")
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        v = Decimal(s)
    except InvalidOperation:
        raise ValueError(f"bad amount {s!r}")
    return -v if neg else v


def parse_date(s: str) -> date | None:
    s = (s or "").strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def parse_bank_csv(data: bytes) -> ParseResult:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))

    res = ParseResult()
    mapping, header_idx = None, -1
    for i, row in enumerate(rows):
        mapping = _map_header(row)
        if mapping:
            header_idx = i
            break
    if not mapping:
        res.warnings.append(
            "No recognizable header row (need a date column and debit/credit/amount column)."
        )
        return res

    def cell(row, key):
        j = mapping.get(key)
        return row[j] if j is not None and j < len(row) else ""

    for i in range(header_idx + 1, len(rows)):
        row = rows[i]
        d = parse_date(cell(row, "date"))
        if d is None:
            if any(c.strip() for c in row):
                res.warnings.append(
                    f"Line {i+1}: skipped (no valid date) — likely footer/summary."
                )
            continue
        try:
            if "debit" in mapping or "credit" in mapping:
                debit, credit = abs(parse_amount(cell(row, "debit"))), abs(
                    parse_amount(cell(row, "credit"))
                )
            else:
                amt = parse_amount(cell(row, "amount"))
                kind = _norm(cell(row, "drcr"))
                is_debit = kind.startswith("d") or (not kind and amt < 0)
                debit, credit = (
                    (abs(amt), Decimal("0")) if is_debit else (Decimal("0"), abs(amt))
                )
            bal = cell(row, "balance")
            balance = parse_amount(bal) if bal.strip() else None
        except ValueError as e:
            res.warnings.append(f"Line {i+1}: skipped ({e}).")
            continue
        if debit == 0 and credit == 0:
            continue
        res.txns.append(
            BankTxn(
                d,
                re.sub(r"\s+", " ", cell(row, "narration")).strip(),
                debit,
                credit,
                cell(row, "ref").strip(),
                balance,
                i + 1,
            )
        )
    return res
