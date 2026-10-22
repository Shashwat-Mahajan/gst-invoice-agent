#!/usr/bin/env python
"""Re-score the HEURISTIC extractor (no LLM, no Groq quota) on the REAL OCR output already stored in MySQL.

Every invoice the pipeline processed saved PaddleOCR's lines in invoices.raw_ocr_output. This replays the
current regex extractor over those lines and scores it against ground_truth.json, so you can iterate on
ocr_extraction.py with zero API cost and see exactly which layouts/degradations still fail.

    pip install pymysql
    python rescore_heuristics.py --email bench3@example.com --dataset benchmark_dataset --backend D:\\gst-agent\\backend

Fields scored: the ones the heuristic attempts (GSTIN, invoice number, subtotal, taxes, total). Name, date,
payment terms and line items are LLM-only by design and are not scored here.
"""

import argparse, json, re, sys, types
from collections import defaultdict
from decimal import Decimal, InvalidOperation

FIELDS = [
    "supplier_gstin",
    "invoice_number",
    "subtotal_amount",
    "cgst_amount",
    "sgst_amount",
    "igst_amount",
    "total_amount",
]
TRUTH_KEY = {
    "supplier_gstin": "supplier_gstin",
    "invoice_number": "invoice_number",
    "subtotal_amount": "subtotal",
    "cgst_amount": "cgst",
    "sgst_amount": "sgst",
    "igst_amount": "igst",
    "total_amount": "total",
}


def load_extractor(backend_dir):
    sys.path.insert(0, backend_dir)
    for name in (
        "paddleocr",
        "pdf2image",
    ):  # heavy OCR libs are not needed to run the regexes
        try:
            __import__(name)
        except ImportError:
            m = types.ModuleType(name)
            m.PaddleOCR = object
            m.convert_from_bytes = lambda *a, **k: []
            sys.modules[name] = m
    from app.services.ocr_extraction import _heuristic_extract

    return _heuristic_extract


def ocr_lines(raw):
    data = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
    return [
        (ln.get("text", ""), float(ln.get("confidence", 0.9)))
        for page in (data or {}).get("pages", [])
        for ln in page.get("lines", [])
    ]


def norm_id(s):
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def is_correct(field, got, want):
    if field in ("supplier_gstin", "invoice_number"):
        return norm_id(got) == norm_id(want)
    try:
        return (
            Decimal(str(got)).quantize(Decimal("0.01"))
            == Decimal(str(want)).quantize(Decimal("0.01"))
            if got not in (None, "")
            else Decimal(str(want)) == 0
        )  # nothing extracted is correct when the true tax is 0
    except InvalidOperation:
        return False


def score(rows, truth, extract):
    """rows: [(filename, raw_ocr_output)] -> (list of per-invoice dicts)"""
    out = []
    for fn, raw in rows:
        t = truth.get(fn)
        if not t or not raw:
            continue
        e = extract(ocr_lines(raw))
        lines = ocr_lines(raw)
        rec = {
            "file": fn,
            "layout": t["layout"],
            "medium": t["medium"],
            "degradation": t["degradation"],
            "ok": {},
            "got": {},
            "lines": [l for l, _ in lines],
        }
        for f in FIELDS:
            got = (e.get(f) or {}).get("value")
            rec["got"][f] = got
            rec["ok"][f] = is_correct(f, got, t[TRUTH_KEY[f]])
        out.append(rec)
    return out


def pct(n, d):
    return f"{100 * n / d:5.1f}%" if d else "  n/a"


def dump(recs, names):
    """Print the raw OCR lines of the chosen invoices, so a failing regex can be diagnosed from real text."""
    for r in recs:
        if any(n in r["file"] for n in names):
            print(f"\n---- OCR lines of {r['file']} ----")
            for i, l in enumerate(r["lines"]):
                print(f"{i:3} {l}")


def report(recs, truth, show=4):
    n = len(recs)
    print(f"\nHeuristic extractor on REAL OCR output of {n} invoices (no LLM)\n")
    print(
        "overall   "
        + "  ".join(f"{f.split('_')[0]:>8}" for f in FIELDS)
        + "   all-correct"
    )
    allok = lambda r: all(r["ok"].values())
    print(
        "          "
        + "  ".join(f"{pct(sum(r['ok'][f] for r in recs), n):>8}" for f in FIELDS)
        + f"   {pct(sum(allok(r) for r in recs), n)}"
    )
    for key in ("layout", "medium", "degradation"):
        print(f"\nby {key}")
        groups = defaultdict(list)
        for r in recs:
            groups[r[key]].append(r)
        for g, rs in sorted(groups.items()):
            print(
                f"  {g:12} n={len(rs):3}  "
                + "  ".join(
                    f"{pct(sum(r['ok'][f] for r in rs), len(rs)):>8}" for f in FIELDS
                )
                + f"   {pct(sum(allok(r) for r in rs), len(rs))}"
            )
    print("\nfirst failures per field (predicted -> truth)")
    for f in FIELDS:
        bad = [r for r in recs if not r["ok"][f]]
        if bad:
            print(f"  {f}: {len(bad)} wrong")
            for r in bad[:show]:
                print(
                    f"     {r['file']:42} {str(r['got'][f])!r:>22} -> {truth[r['file']][TRUTH_KEY[f]]!r}"
                )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--email",
        required=True,
        help="benchmark account whose invoices to replay, e.g. bench3@example.com",
    )
    ap.add_argument("--dataset", default="benchmark_dataset")
    ap.add_argument("--backend", default=r"D:\gst-agent\backend")
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=3307)
    ap.add_argument("--user", default="gst")
    ap.add_argument("--password", default="gst_dev_password")
    ap.add_argument("--db", default="gst_agent")
    ap.add_argument(
        "--degradation",
        default="",
        help="only these levels, e.g. clean,mild (heavy scans are an LLM job)",
    )
    ap.add_argument("--show", type=int, default=4, help="failures to list per field")
    ap.add_argument(
        "--dump",
        default="",
        help="comma-separated file-name parts whose raw OCR lines to print, e.g. inv_050,inv_062",
    )
    a = ap.parse_args()
    import pymysql

    conn = pymysql.connect(
        host=a.host, port=a.port, user=a.user, password=a.password, database=a.db
    )
    with conn.cursor() as cur:
        cur.execute(
            "SELECT original_filename, raw_ocr_output FROM invoices WHERE organization_id="
            "(SELECT organization_id FROM users WHERE email=%s)",
            (a.email,),
        )
        rows = cur.fetchall()
    truth = json.load(open(f"{a.dataset}/ground_truth.json", encoding="utf-8"))
    recs = score(rows, truth, load_extractor(a.backend))
    if a.degradation:
        keep = {d.strip() for d in a.degradation.split(",")}
        recs = [r for r in recs if r["degradation"] in keep]
    report(recs, truth, show=a.show)
    if a.dump:
        dump(recs, [n.strip() for n in a.dump.split(",") if n.strip()])


if __name__ == "__main__":
    main()
