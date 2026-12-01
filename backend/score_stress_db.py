import json
from collections import Counter
from decimal import Decimal, InvalidOperation

from app.core.db import SessionLocal
from app.models.invoice import Invoice


def dec(v):
    try:
        return Decimal(str(v).replace(",", "")) if v not in (None, "") else Decimal("0")
    except InvalidOperation:
        return None


def norm(s):
    return " ".join(str(s or "").lower().replace("&", "and").replace(".", " ").split())


CHECKS = [
    ("supplier_name", "supplier_name", "text"),
    ("supplier_gstin", "supplier_gstin", "exact"),
    ("invoice_number", "invoice_number", "exact"),
    ("invoice_date", "invoice_date", "exact"),
    ("payment_terms", "payment_terms", "text"),
    ("subtotal_amount", "subtotal", "money"),
    ("cgst_amount", "cgst", "money"),
    ("sgst_amount", "sgst", "money"),
    ("igst_amount", "igst", "money"),
    ("total_amount", "total", "money"),
]

truth = json.load(open("/tmp/stress/ground_truth.json", encoding="utf-8"))
db = SessionLocal()
rows = (
    db.query(Invoice)
    .filter(Invoice.original_filename.in_(list(truth)))
    .order_by(Invoice.created_at)
    .all()
)
print("rows:", len(rows), "| per organization:", dict(Counter(str(r.organization_id) for r in rows)))
latest = {r.original_filename: r for r in rows}

n = ok = caught = silent = 0
for name in sorted(truth):
    t, g = truth[name], latest.get(name)
    if g is None:
        print(f"{t['layout']:4} MISSING in database: {name}")
        continue
    n += 1
    bad = []
    for af, tf, kind in CHECKS:
        got, want = getattr(g, af), t[tf]
        if hasattr(got, "isoformat"):
            got = got.isoformat()
        if kind == "money":
            good = dec(got) == dec(want)
        elif kind == "text":
            good = norm(got) == norm(want)
        else:
            good = (got or "") == want
        if not good:
            bad.append(f"{af}: want {want!r} got {got!r}")
    want_items = sorted(dec(x["amount"]) for x in t["line_items"])
    got_items = sorted(dec(x.get("amount")) for x in (g.line_items or []))
    if want_items != got_items:
        bad.append(f"line_items: want {len(want_items)} items, got {len(got_items)}")
    status = str(getattr(g.status, "value", g.status)).lower()
    if not bad:
        ok += 1
        tag = "OK"
    elif status == "extracted":
        silent += 1
        tag = "SILENT ERROR"
    else:
        caught += 1
        tag = "caught in review"
    print(f"{t['layout']:4} {t['medium']:11} {status:12} {tag}")
    for b in bad:
        print("        ", b)

print(f"\nscored {n} | every field correct {ok} | wrong and sent to review {caught} | WRONG BUT EXTRACTED (silent) {silent}")
db.close()