import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

from app.services.ocr_extraction import _heuristic_extract
from app.services.text_layer import extract_text_layer

ROOT = Path("/tmp/seed7")
CHECK = {
    "supplier_gstin": "true_supplier_gstin",
    "invoice_number": "true_invoice_number",
    "invoice_date": "true_invoice_date",
    "subtotal_amount": "true_subtotal",
    "cgst_amount": "true_cgst",
    "sgst_amount": "true_sgst",
    "igst_amount": "true_igst",
    "total_amount": "true_total",
}
MONEY = {"subtotal_amount", "cgst_amount", "sgst_amount", "igst_amount", "total_amount"}


def money(v):
    try:
        return Decimal(str(v).replace(",", "")) if v not in (None, "") else Decimal("0")
    except InvalidOperation:
        return None


with open("/tmp/results.csv", newline="", encoding="utf-8") as fh:
    rows = [r for r in csv.DictReader(fh) if r["medium"] == "digital_pdf"]

stats = {k: [0, 0] for k in CHECK}
fallback, wrong_confident = [], []
for r in rows:
    layer = extract_text_layer((ROOT / r["file"]).read_bytes())
    if layer is None:
        fallback.append(r["file"])
        continue
    ex = _heuristic_extract([(ln, 1.0) for p in layer for ln in p], exact=True)
    for key, col in CHECK.items():
        got = ex.get(key, {}).get("value")
        want = r[col]
        ok = (money(got) == money(want)) if key in MONEY else (str(got or "") == want)
        stats[key][1] += 1
        stats[key][0] += ok
        if not ok:
            conf = ex.get(key, {}).get("confidence", 0)
            print(f'{r["file"]}  {key}: expected {want!r} got {got!r} (confidence {conf})')
            if conf >= 0.99:
                wrong_confident.append((r["file"], key))

print()
for k, (good, n) in stats.items():
    print(f"{k:16} {good}/{n}")
print("used OCR fallback (no usable text layer):", len(fallback), fallback[:5])
print("WRONG AT CONFIDENCE >= 0.99 (silent-error candidates):", len(wrong_confident))
