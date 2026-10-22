#!/usr/bin/env python
"""Explain WHY invoices failed: reads benchmark_results/results.csv and classifies each wrong field.

python analyze_failures.py                       (uses benchmark_results\results.csv)
python analyze_failures.py path\to\results.csv
"""

import collections, csv, re, sys
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher

BUYER_GSTIN = (
    "27LENBC8779D1ZM"  # printed on every synthetic invoice under "Bill To" (the trap)
)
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
norm = lambda s: re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def diff_kind(f, pred, true):
    if pred in ("", None, "None"):
        return "missing (nothing extracted)"
    if f == "supplier_gstin":
        if norm(pred) == BUYER_GSTIN:
            return "BUYER's GSTIN picked instead of supplier's"
        a, b = norm(pred), norm(true)
        if len(a) == len(b):
            n = sum(x != y for x, y in zip(a, b))
            return f"{n} character(s) misread" + (" (OCR-style)" if n <= 2 else "")
        return f"wrong length ({len(a)} vs {len(b)})"
    if f in ("subtotal", "cgst", "sgst", "igst", "total"):
        try:
            d = Decimal(pred) - Decimal(true)
            return f"off by {d}" if d else "equal"
        except InvalidOperation:
            return "not a number"
    if f == "invoice_number":
        a, b = norm(pred), norm(true)
        if a in b or b in a:
            return "partial/extra characters"
        return f"{sum(x != y for x, y in zip(a, b)) + abs(len(a) - len(b))} character difference"
    r = SequenceMatcher(None, str(pred).lower(), str(true).lower()).ratio()
    return f"different (similarity {r:.2f})"


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "benchmark_results/results.csv"
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    print(f"{len(rows)} scored invoices from {path}\n")
    kinds = collections.defaultdict(collections.Counter)
    for f in FIELDS:
        bad = [r for r in rows if r[f"ok_{f}"] != "True"]
        if not bad:
            continue
        print(f"== {f}: {len(bad)} wrong of {len(rows)}")
        for r in bad:
            k = diff_kind(f, r[f"pred_{f}"], r[f"true_{f}"])
            kinds[f][
                k.split(" (")[0] if f != "supplier_gstin" else k.split(" (")[0]
            ] += 1
            extra = (
                f"  [checksum flag: {r['gstin_flag']}]" if f == "supplier_gstin" else ""
            )
            print(
                f"   {r['file']} ({r['medium']}/{r['degradation']}, status={r['status']}, dup={r['dup']})\n"
                f"      predicted: {r[f'pred_{f}']!r}\n      truth:     {r[f'true_{f}']!r}\n      -> {k}{extra}"
            )
        print()
    if kinds["supplier_gstin"]:
        print("GSTIN error types:", dict(kinds["supplier_gstin"]))
    d = collections.Counter(r["dup"] for r in rows)
    print(
        "\nDuplicate-detector verdicts (every invoice is unique, so only 'none' is correct):",
        dict(d),
    )
    print("Statuses:", dict(collections.Counter(r["status"] for r in rows)))
    anyw = lambda r: any(
        r[f"ok_{f}"] != "True" for f in FIELDS[:1] + FIELDS[1:4] + FIELDS[5:]
    )
    wrong = [r for r in rows if anyw(r)]
    print(
        f"\nWrong invoices ({len(wrong)}) and what else was flagged on them. If an invoice is wrong, was sent to review,"
    )
    print(
        "and has dup=none with both flags valid/not_checked, the review gate caught it for some OTHER reason (e.g. confidence):"
    )
    for r in wrong:
        print(
            f"   {r['file']:42} status={r['status']:12} dup={r['dup']:11} gstin_flag={r['gstin_flag'] or '-':11} totals_flag={r['totals_flag'] or '-'}"
        )
    wrong_ok = [
        r
        for r in rows
        if any(r[f"ok_{f}"] != "True" for f in FIELDS[:1] + FIELDS[1:4] + FIELDS[5:])
        and r["status"] == "extracted"
    ]
    print(f"Silent errors (wrong but status 'extracted'): {len(wrong_ok)}")
    for r in wrong_ok:
        print("  ", r["file"], f"({r['medium']}/{r['degradation']})")
        for f in FIELDS:
            if r[f"ok_{f}"] != "True":
                print(
                    f"       {f}: predicted {r[f'pred_{f}']!r}  truth {r[f'true_{f}']!r}  -> {diff_kind(f, r[f'pred_{f}'], r[f'true_{f}'])}"
                )

    # LLM outage detector: supplier_name, invoice_date and subtotal can only be produced reliably by the LLM
    # pass when they are present on the invoice. All three empty on one invoice means that pass returned nothing.
    def no_llm(r):
        return all(
            r[f"pred_{f}"] in ("", "None", None)
            for f in ("supplier_name", "invoice_date")
        )

    out = sorted(r["file"] for r in rows if no_llm(r))
    print(
        f"\nLikely LLM-pass failures (supplier_name AND invoice_date both empty): {len(out)} of {len(rows)}"
    )
    if out:
        print(f"   first {out[0]}   last {out[-1]}")
        nums = sorted(int(re.search(r"inv_(\d+)", f).group(1)) for f in out)
        runs, start, prev = [], nums[0], nums[0]
        for n in nums[1:]:
            if n != prev + 1:
                runs.append((start, prev))
                start = n
            prev = n
        runs.append((start, prev))
        print(
            "   contiguous ranges (invoice numbers):",
            ", ".join(f"{a}-{b}" if a != b else str(a) for a, b in runs),
        )
    ok_rows = [r for r in rows if not no_llm(r)]
    if out and ok_rows:
        good = [
            r
            for r in ok_rows
            if all(
                r[f"ok_{f}"] == "True" for f in FIELDS[:1] + FIELDS[1:4] + FIELDS[5:]
            )
        ]
        print(
            f"   Scoring only the {len(ok_rows)} invoices where the LLM pass worked: {len(good)} fully correct "
            f"({100*len(good)/len(ok_rows):.0f}%); silent errors among them: "
            f"{sum(1 for r in ok_rows if r in wrong_ok)}"
        )


if __name__ == "__main__":
    main()
