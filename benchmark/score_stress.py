import json
import os
from decimal import Decimal, InvalidOperation

import requests

API = "http://localhost:8000"
EMAIL, PASSWORD = "stress1@example.com", "stress1pw"
DATASET = "benchmark/benchmark_dataset_stress"
STATE = "benchmark/results_stress/uploaded.json"


def dec(v):
    try:
        return Decimal(str(v).replace(",", "")) if v not in (None, "") else Decimal("0")
    except InvalidOperation:
        return None


def norm(s):
    return " ".join(str(s or "").lower().replace("&", "and").replace(".", " ").split())


CHECKS = [  # (api field, truth field, kind)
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

truth = json.load(open(f"{DATASET}/ground_truth.json", encoding="utf-8"))
tok = requests.post(API + "/auth/login", data={"username": EMAIL, "password": PASSWORD}, timeout=30).json()["access_token"]
h = {"Authorization": "Bearer " + tok}
inv = requests.get(API + "/invoices", headers=h, timeout=120).json()
if isinstance(inv, dict):
    inv = inv.get("items") or inv.get("invoices") or []
print("invoices visible to", EMAIL, ":", len(inv))

latest = {}
for i in sorted(inv, key=lambda x: x.get("created_at") or ""):
    latest[i["original_filename"]] = i

if os.path.exists(STATE):
    state = json.load(open(STATE))
    bad = [n for n, iid in state.items() if n in latest and latest[n]["id"] != iid]
    print("state file entries:", len(state), "| ids that do not match the server:", len(bad))

n = ok = silent = caught = 0
for name in sorted(truth):
    t, g = truth[name], latest.get(name)
    if g is None:
        print(f"{t['layout']:4} MISSING on server: {name}")
        continue
    n += 1
    bad = []
    for af, tf, kind in CHECKS:
        got, want = g.get(af), t[tf]
        if kind == "money":
            good = dec(got) == dec(want)
        elif kind == "text":
            good = norm(got) == norm(want)
        else:
            good = (got or "") == want
        if not good:
            bad.append(f"{af}: want {want!r} got {got!r}")
    want_items = sorted(dec(x["amount"]) for x in t["line_items"])
    got_items = sorted(dec(x.get("amount")) for x in (g.get("line_items") or []))
    if want_items != got_items:
        bad.append(f"line_items: want {len(want_items)} items, got {len(got_items)}")
    status = str(g["status"]).lower()
    if not bad:
        ok += 1
    elif status == "extracted":
        silent += 1
    else:
        caught += 1
    tag = "OK" if not bad else ("SILENT ERROR" if status == "extracted" else "caught in review")
    print(f"{t['layout']:4} {t['medium']:11} {status:12} {tag}")
    for b in bad:
        print("        ", b)

print(f"\nscored {n} | every field correct {ok} | wrong and sent to review {caught} | WRONG BUT EXTRACTED (silent) {silent}")