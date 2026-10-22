#!/usr/bin/env python
"""Run the synthetic invoice benchmark against a live GST Invoice Agent API and score it.

Use a DEDICATED benchmark account (register a new user via POST /auth/register) so the
100 test invoices don't land in your real org's review queue / exception list.

    pip install requests
    python run_benchmark.py --email bench@example.com --password '...' --dataset benchmark_dataset

Re-runnable: uploaded invoice ids are saved in <out>/uploaded.json, so after a crash or
timeout a re-run only polls/scores (add --reupload to start over).
"""

import argparse, csv, json, mimetypes, os, re, sys, time
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from pathlib import Path

import requests

PENDING = {"uploaded", "processing"}
LEGAL = {"pvt", "private", "ltd", "limited", "llp", "co", "and"}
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
HEADLINE = [
    "supplier_name",
    "supplier_gstin",
    "invoice_number",
    "invoice_date",
    "subtotal",
    "cgst",
    "sgst",
    "igst",
    "total",
]  # what you'd need right to skip human review
API_FIELD = {
    "subtotal": "subtotal_amount",
    "cgst": "cgst_amount",
    "sgst": "sgst_amount",
    "igst": "igst_amount",
    "total": "total_amount",
}


# ---------------------------------------------------------------- comparison helpers
def norm_name(s):
    s = re.sub(r"[^a-z0-9 ]", " ", (s or "").lower().replace("&", " and "))
    return " ".join(t for t in s.split() if t not in LEGAL)


def norm_id(s):
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def money(x):
    if x is None or x == "":
        return Decimal("0.00")
    try:
        return Decimal(str(x)).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def terms_days(t):
    if not t:
        return None
    if re.search(
        r"\b(immediate|on receipt|upon receipt|advance|prepaid|cod|on delivery)\b",
        t,
        re.I,
    ):
        return 0
    m = re.search(r"(\d{1,3})\s*(?:days?|d)\b", t, re.I) or re.search(
        r"net\s*(\d{1,3})", t, re.I
    )
    return int(m.group(1)) if m else None


def compare(truth, pred):
    """-> {field: bool} plus line-item stats."""
    ok = {
        "supplier_name": norm_name(pred.get("supplier_name"))
        == norm_name(truth["supplier_name"]),
        "supplier_gstin": norm_id(pred.get("supplier_gstin"))
        == norm_id(truth["supplier_gstin"]),
        "invoice_number": norm_id(pred.get("invoice_number"))
        == norm_id(truth["invoice_number"]),
        "invoice_date": (pred.get("invoice_date") or "")[:10] == truth["invoice_date"],
        "payment_terms": terms_days(pred.get("payment_terms"))
        == truth["payment_terms_days"],
    }
    for f in ("subtotal", "cgst", "sgst", "igst", "total"):
        ok[f] = money(pred.get(API_FIELD[f])) == money(truth[f])
    t_items, p_items = truth["line_items"], list(pred.get("line_items") or [])
    matched = 0
    for ti in t_items:
        for pi in p_items:
            if (
                money(pi.get("amount")) == money(ti["amount"])
                and SequenceMatcher(
                    None, norm_name(pi.get("description")), norm_name(ti["description"])
                ).ratio()
                >= 0.8
            ):
                p_items.remove(pi)
                matched += 1
                break
    return ok, dict(
        items_true=len(t_items),
        items_pred=len(pred.get("line_items") or []),
        items_matched=matched,
    )


# ---------------------------------------------------------------- API
class Api:
    def __init__(self, base, email, password):
        self.base = base.rstrip("/")
        r = requests.post(
            f"{self.base}/auth/login",
            data={"username": email, "password": password},
            timeout=30,
        )
        if r.status_code != 200:
            sys.exit(f"Login failed ({r.status_code}): {r.text[:200]}")
        self.h = {"Authorization": f"Bearer {r.json()['access_token']}"}

    def upload(self, path: Path):
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        with open(path, "rb") as fh:
            r = requests.post(
                f"{self.base}/invoices/upload",
                headers=self.h,
                timeout=120,
                files={"file": (path.name, fh, ctype)},
            )
        r.raise_for_status()
        return r.json()["id"]

    def existing_by_filename(self):
        """filename -> id of invoices already in this account (newest wins). Makes uploads idempotent:
        a request that timed out client-side may still have created the invoice server-side.
        """
        try:
            r = requests.get(f"{self.base}/invoices", headers=self.h, timeout=60)
            r.raise_for_status()
            rows = sorted(r.json(), key=lambda i: i.get("created_at") or "")
        except Exception:
            return {}
        return {i["original_filename"]: i["id"] for i in rows}

    def get(self, invoice_id):
        r = requests.get(
            f"{self.base}/invoices/{invoice_id}", headers=self.h, timeout=30
        )
        r.raise_for_status()
        return r.json()


# ---------------------------------------------------------------- reporting
def pct(n, d):
    return f"{100 * n / d:.1f}%" if d else "n/a"


def table(headers, rows):
    out = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
    ]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def summarize(results, failures, truth_n):
    L = [
        f"# Benchmark summary\n\nGenerated {datetime.now():%Y-%m-%d %H:%M}. "
        f"**Synthetic** invoices (4 layouts, 4 media/degradation types): scores here show how the pipeline behaves on "
        f"these templates, not on arbitrary real-world invoices.\n",
        f"- Invoices in dataset: {truth_n}\n- Scored (extraction finished): {len(results)}\n"
        f"- Failed / timed out / errored: {len(failures)}\n",
    ]
    n = len(results)
    if not n:
        return "\n".join(L + ["No scored results."])
    L.append("## Field accuracy (overall)\n")
    L.append(
        table(
            ["Field", "Correct", "Accuracy"],
            [
                [
                    f,
                    sum(r["ok"][f] for r in results),
                    pct(sum(r["ok"][f] for r in results), n),
                ]
                for f in FIELDS
            ],
        )
    )
    ti = sum(r["li"]["items_true"] for r in results)
    tm = sum(r["li"]["items_matched"] for r in results)
    tp = sum(r["li"]["items_pred"] for r in results)
    L.append(
        f"\n**Line items:** recall {pct(tm, ti)} ({tm}/{ti} true items matched on amount+description), "
        f"precision {pct(tm, tp)}; invoices with exactly the right item count: "
        f"{pct(sum(r['li']['items_true'] == r['li']['items_pred'] for r in results), n)}.\n"
    )
    good = [r for r in results if all(r["ok"][f] for f in HEADLINE)]
    bad = [r for r in results if r not in good]
    L.append("## Straight-through quality\n")
    L.append(
        f"- Invoices with **every headline field correct**: {len(good)}/{n} ({pct(len(good), n)})"
    )
    silent = [r for r in bad if r["status"] == "extracted"]
    L.append(
        f"- **Silent errors** (some field wrong but status `extracted`, i.e. not sent to review): "
        f"{len(silent)}/{len(bad)} of wrong invoices ({pct(len(silent), len(bad))}). This is the dangerous number."
    )
    unnec = [r for r in good if r["status"] == "needs_review"]
    L.append(
        f"- **Unnecessary reviews** (all fields correct but sent to `needs_review`): {len(unnec)}/{len(good)} ({pct(len(unnec), len(good))})"
    )
    wrong_g = [r for r in results if not r["ok"]["supplier_gstin"]]
    L.append(
        f"- Wrong GSTINs caught by the checksum flag: {sum(r['gstin_flag'] == 'invalid' for r in wrong_g)}/{len(wrong_g)}"
    )
    wrong_t = [
        r
        for r in results
        if not all(r["ok"][f] for f in ("subtotal", "cgst", "sgst", "igst", "total"))
    ]
    L.append(
        f"- Wrong amounts caught by the totals-reconcile flag: {sum(r['totals_flag'] == 'invalid' for r in wrong_t)}/{len(wrong_t)} "
        f"(an error that still adds up cannot be caught this way)"
    )
    dup = [r for r in results if r["dup"] in ("exact", "near")]
    L.append(
        f"- **False duplicate flags** (every invoice here is unique): {len(dup)}/{n} ({pct(len(dup), n)})"
    )
    L.append(
        f"- Final status mix: "
        + ", ".join(
            f"{k}={v}"
            for k, v in sorted(
                {
                    s: sum(r["status"] == s for r in results)
                    for s in {r["status"] for r in results}
                }.items()
            )
        )
        + "\n"
    )
    for key, title in (
        ("medium", "Medium"),
        ("degradation", "Degradation"),
        ("layout", "Layout"),
        ("tax_type", "Tax type"),
    ):
        groups = defaultdict(list)
        for r in results:
            groups[r[key]].append(r)
        L.append(f"## By {title.lower()}\n")
        L.append(
            table(
                [title, "n", "All headline correct"] + [f for f in HEADLINE],
                [
                    [
                        g,
                        len(rs),
                        pct(
                            sum(all(x["ok"][f] for f in HEADLINE) for x in rs), len(rs)
                        ),
                    ]
                    + [pct(sum(x["ok"][f] for x in rs), len(rs)) for f in HEADLINE]
                    for g, rs in sorted(groups.items())
                ],
            )
        )
        L.append("")
    if failures:
        L.append("## Failures\n")
        L += [f"- `{f}`: {why}" for f, why in failures]
    return "\n".join(L)


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--email", default=os.getenv("BENCH_EMAIL"))
    ap.add_argument("--password", default=os.getenv("BENCH_PASSWORD"))
    ap.add_argument("--dataset", default="benchmark_dataset")
    ap.add_argument("--out", default="benchmark_results")
    ap.add_argument(
        "--limit",
        type=int,
        default=0,
        help="only the first N files (try --limit 5 first)",
    )
    ap.add_argument(
        "--delay",
        type=float,
        default=2.0,
        help="seconds between uploads (LLM rate limits)",
    )
    ap.add_argument(
        "--timeout",
        type=int,
        default=240,
        help="seconds to wait per invoice for extraction",
    )
    ap.add_argument("--reupload", action="store_true")
    ap.add_argument(
        "--max-consecutive-failures",
        type=int,
        default=3,
        help="stop uploading after this many files fail in a row (backend is probably down/overloaded)",
    )
    a = ap.parse_args()
    if not a.email or not a.password:
        sys.exit("Provide --email and --password (or BENCH_EMAIL / BENCH_PASSWORD).")

    ds, out = Path(a.dataset), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    truth = json.loads((ds / "ground_truth.json").read_text())
    files = sorted(truth)[: a.limit or None]
    state_file = out / "uploaded.json"
    ids = (
        {}
        if a.reupload or not state_file.exists()
        else json.loads(state_file.read_text())
    )
    api = Api(a.api, a.email, a.password)
    failures, t0 = [], {}

    def adopt_existing():
        remote = api.existing_by_filename()
        for name in files:
            if name not in ids and name in remote:
                ids[name] = remote[name]
                t0[name] = time.time()
                state_file.write_text(json.dumps(ids))
                print(f"  already on the server, not re-uploading: {name}")

    adopt_existing()
    consecutive, stopped_early = 0, False
    for i, f in enumerate(files, 1):
        if f in ids:
            continue
        err = None
        for attempt in (1, 2):  # one retry after a pause
            if attempt == 2:
                adopt_existing()  # the first attempt may have succeeded server-side
                if f in ids:
                    err = None
                    break
            try:
                ids[f] = api.upload(ds / f)
                t0[f] = time.time()
                state_file.write_text(json.dumps(ids))
                print(f"[{i}/{len(files)}] uploaded {f}")
                err = None
                break
            except Exception as e:
                err = e
                print(
                    f"[{i}/{len(files)}] upload attempt {attempt} failed for {f}: {str(e)[:120]}"
                )
                if attempt == 1:
                    time.sleep(15)
        if err is None:
            consecutive = 0
        else:
            failures.append((f, f"upload failed: {err}"))
            consecutive += 1
            if consecutive >= a.max_consecutive_failures:
                stopped_early = True
                print(
                    f"\nSTOPPING: {consecutive} uploads in a row failed. The backend looks down or overloaded. "
                    f"Fix it (docker compose ps / logs), then re-run the same command: it resumes and retries only the missing files.\n"
                )
                break
        time.sleep(a.delay)

    pending = {f: ids[f] for f in files if f in ids}
    done, deadline = {}, {f: t0.get(f, time.time()) + a.timeout for f in pending}
    while pending:
        for f, iid in list(pending.items()):
            try:
                inv = api.get(iid)
            except Exception as e:
                failures.append((f, f"poll failed: {e}"))
                del pending[f]
                continue
            if inv["status"] not in PENDING:
                done[f] = inv
                del pending[f]
            elif time.time() > deadline[f]:
                failures.append(
                    (f, f"timed out after {a.timeout}s (status {inv['status']})")
                )
                del pending[f]
        if pending:
            print(f"  waiting on {len(pending)} invoice(s)...")
            time.sleep(4)

    results = []
    for f, inv in done.items():
        t = truth[f]
        ok, li = compare(t, inv)
        results.append(
            dict(
                file=f,
                layout=t["layout"],
                medium=t["medium"],
                degradation=t["degradation"],
                tax_type=t["tax_type"],
                ok=ok,
                li=li,
                status=inv["status"],
                gstin_flag=inv.get("gstin_checksum_valid"),
                totals_flag=inv.get("totals_reconciled"),
                dup=inv.get("duplicate_status"),
                pred=inv,
                truth=t,
            )
        )

    with open(out / "results.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(
            [
                "file",
                "layout",
                "medium",
                "degradation",
                "tax_type",
                "status",
                "gstin_flag",
                "totals_flag",
                "dup",
                "items_true",
                "items_pred",
                "items_matched",
            ]
            + [f"ok_{x}" for x in FIELDS]
            + [f"pred_{x}" for x in FIELDS]
            + [f"true_{x}" for x in FIELDS]
        )
        for r in results:
            p, t = r["pred"], r["truth"]
            pv = [p.get(API_FIELD.get(x, x)) for x in FIELDS]
            w.writerow(
                [
                    r["file"],
                    r["layout"],
                    r["medium"],
                    r["degradation"],
                    r["tax_type"],
                    r["status"],
                    r["gstin_flag"],
                    r["totals_flag"],
                    r["dup"],
                    r["li"]["items_true"],
                    r["li"]["items_pred"],
                    r["li"]["items_matched"],
                ]
                + [r["ok"][x] for x in FIELDS]
                + pv
                + [t[x] for x in FIELDS]
            )
    md = summarize(results, failures, len(files))
    if stopped_early:
        md = (
            "> **Run stopped early: backend stopped accepting uploads. Results below cover only the invoices that were uploaded.**\n\n"
            + md
        )
    (out / "summary.md").write_text(md, encoding="utf-8")
    print("\n" + md + f"\n\nWrote {out}/summary.md and {out}/results.csv")


if __name__ == "__main__":
    main()
