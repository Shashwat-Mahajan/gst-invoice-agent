import csv

FIELDS = [
    "supplier_name",
    "supplier_gstin",
    "invoice_number",
    "invoice_date",
    "payment_terms",
    "subtotal",
    "cgst",
    "sgst",
    "igst",
    "total",
]

with open("benchmark/results_seed7/results.csv", newline="", encoding="utf-8") as fh:
    for row in csv.DictReader(fh):
        if row["degradation"] not in ("clean", "mild"):
            continue
        bad = [f for f in FIELDS if row["ok_" + f] == "False"]
        if not bad:
            continue
        print(f'{row["file"]}  [{row["status"]}]')
        for f in bad:
            print(f'    {f}: expected {row["true_" + f]!r}  got {row["pred_" + f]!r}')
