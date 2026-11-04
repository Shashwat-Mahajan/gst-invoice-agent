# GST Invoice & Cash-Flow Ops Agent

Backend for processing Indian GST invoices: extract the fields, check them, flag anything doubtful for a human, and never let a wrong value through silently. Built for small and mid-size businesses that currently key invoices into accounting software by hand.

The design goal is not "highest extraction accuracy". It is **making errors visible**: every invoice is either confidently correct or lands in an exception queue with the reason attached.

## What it does

- **Invoice extraction** from digital PDFs, scanned PDFs, PNGs and phone photos: supplier name and GSTIN, invoice number and date, subtotal, CGST/SGST/IGST, total, payment terms, line items.
- **Deterministic checks** that cost nothing: GSTIN checksum, subtotal + taxes = total reconciliation, and a grounding check (a value must be findable in the document text or it is flagged).
- **Duplicate detection**: exact match on supplier + number + total, plus near-duplicate candidates from vector search that are confirmed against the actual fields before anything is flagged.
- **Exception queue**: anything low-confidence, failing validation, duplicated, missing a core field, or with a failed LLM pass goes to `needs_review`. Reviewed and approved invoices are never overwritten.
- **Multi-tenant** by organization, with roles (owner, accountant), JWT auth and an audit log of state changes.
- **Operations**: reprocess endpoints for stuck invoices, LLM quota handling that waits and retries instead of finishing degraded, bank-statement import with reconciliation suggestions that a human confirms or rejects, and export of approved invoices. Payment-reminder drafts (human approval required) are in progress.

## How an invoice flows

```mermaid
flowchart LR
  A["Upload API (FastAPI)"] --> S[("MinIO: files")]
  A --> DB[("MySQL")]
  A --> Q[("Redis queue")]
  Q --> W["Celery worker"]
  W --> T{"Digital PDF with<br/>a trustworthy text layer?"}
  T -- yes --> X["Exact text (pypdf)"]
  T -- no --> O["PaddleOCR"]
  X --> H["Regex extraction"]
  O --> H
  H --> L["Groq vision model:<br/>low-confidence fields only"]
  L --> G["Grounding + GSTIN checksum<br/>+ totals reconciliation"]
  G --> D["Duplicate check: exact match,<br/>then ChromaDB candidates<br/>confirmed by field rules"]
  D --> R{"Anything doubtful?"}
  R -- no --> E["extracted"]
  R -- yes --> V["needs_review queue"]
```

Design decisions worth knowing:

- **Digital PDFs skip OCR.** If page 1 has a text layer and no embedded image, the exact characters are read directly. OCR was turning `SI/2958` into `S1/2958` on clean digital PDFs, the only silent error in the first development benchmark. When the text layer is absent or untrustworthy, the pipeline falls back to OCR.
- **The LLM only sees what the cheap layers could not settle.** Fields the regex pass is confident about are not sent to the model, which keeps token use low on a free-tier quota.
- **Embedding similarity only proposes duplicates.** On the first development benchmark, vector similarity alone flagged about 12% of unique invoices (similar supplier names, digit-heavy text look "close" to the model). A candidate now has to match on GSTIN identity plus invoice number, or number-close plus total, or total plus date.
- **The buyer's GSTIN is never accepted as the supplier's.** It is parsed from the "Bill To" block and excluded from both the regex and the LLM result.
- **LLM quota is handled, not ignored.** A daily-cap 429 makes the task park the invoice and retry after the wait Groq reports, up to about 22 hours. A stale or duplicate task delivery cannot overwrite an invoice that has already finished or holds human work.

## Benchmark

100 synthetic invoices (seed 11), four layouts, four media types (digital PDF, scanned PDF, PNG, phone-style JPEG), three degradation levels. Ground truth comes from the generator.

**Method.** The pipeline was developed against a different set (seed 7). Seed 11 was generated afterwards and scored once, with the backend frozen at git tag `seed11-run` (`402dc4c`) and results committed in `7d03429`. Regenerating the set with `--seed 11` produces an identical `ground_truth.json`. No invoice finished with a failed or skipped LLM pass. Backend changes made after the tag (for example the date-grounding fix described below) are not reflected in these numbers.

| Result (n = 100) | |
|---|---|
| Every headline field correct | **75 / 100** |
| Silent errors (a field wrong, status `extracted`) | **0 / 25** wrong invoices |
| False duplicate flags (every invoice is unique) | 0 / 100 |
| Unnecessary reviews (all correct, sent to review anyway) | 1 / 75 |
| Wrong GSTINs caught by the checksum | 20 / 22 |
| Wrong amounts caught by the totals check | 6 / 7 |
| Line items: recall / precision | 99.1% / 99.1% |

| Slice | n | Every headline field correct |
|---|---|---|
| Digital PDF | 40 | 100% |
| PNG | 15 | 100% |
| JPEG photo | 25 | 40% |
| Scanned PDF | 20 | 50% |
| Clean | 48 | 100% |
| Mild degradation | 27 | 100% |
| **Heavy degradation** | 25 | **0%** |

Per-field accuracy: supplier name 100%, GSTIN 78%, invoice number 91%, date 93%, payment terms 100%, subtotal 94%, CGST 98%, SGST 98%, IGST 99%, total 99%.

**How to read this honestly**

- **Every error is in the heavy-degradation invoices, and every one of them went to review.** The system does not read heavily degraded scans and photos reliably (GSTIN correct on 12% of them). Its job there is to refuse to guess.
- **"0 of 25" is not a zero rate.** With 25 wrong invoices, the 95% upper bound on the true silent-error rate is about 12%.
- **The headline 75% depends on the mix.** A quarter of this set is heavily degraded by design. A mix with fewer bad scans would score higher, and a worse one lower.
- **The two GSTIN checksum misses** (3 and 4 characters misread, still a valid checksum) are expected: a single check character passes a multi-character error about 1 time in 36. Both were still routed to review by the grounding check and confidence gating, which is why the checksum is one layer among several.
- **The data is synthetic**, generated from four templates by code in this repo. It shows how the pipeline behaves on these templates, not on arbitrary real-world invoices. Real invoices are the next validation step.

### Synthetic stress set (development data)

A second set of 20 invoices (`benchmark/generate_stress_set.py`, seed 21) targets what the four benchmark templates cannot: unfamiliar label wording ("Sold By", "Document No.", "Invoice Value", "Central GST"), ordinal and month-first dates, 80 mm thermal receipts, rotated and blurred images, image-only scan PDFs, and a layout that prints the buyer block before the supplier block. It was used to find bugs, not to measure accuracy. 19 of 20 invoices come out with every field correct and none are wrong but accepted; the one wrong invoice (buyer block first, supplier GSTIN not found) is routed to review.

The run found one bug that sent correct invoices to review: dates such as "18th May 2026" and "May 18, 2026" failed the grounding check. It is fixed. Because the pipeline was fixed against this set, treat it as coverage and not as an accuracy figure.

## Run it locally

Requires Docker Desktop.

```bash
cp backend/.env.example backend/.env     # then fill in the values, including GROQ_API_KEY
docker compose up -d --build
```

The API is at `http://localhost:8000` (interactive docs at `/docs`). The first task downloads the OCR and embedding models; the embedding model is cached in a named volume afterwards. Do not run `docker compose down -v`, which deletes that cache and the database.

Create an account, then use `/docs` to log in and upload an invoice:

```bash
curl -X POST http://localhost:8000/auth/register -H "Content-Type: application/json" \
  -d '{"organization_name":"My Org","email":"me@example.com","password":"change-me"}'
```

Tests (the same command CI runs):

```bash
docker compose exec backend python -m pytest -q tests
```

## Reproduce the benchmark

The benchmark scripts run on the host, not in Docker:

```bash
pip install reportlab numpy pillow requests
python benchmark/generate_invoices.py --out benchmark/benchmark_dataset_seed11 --count 100 --seed 11
python benchmark/run_benchmark.py --email BENCH_EMAIL --password BENCH_PASSWORD \
  --dataset benchmark/benchmark_dataset_seed11 --out benchmark/results_seed11
```

Use a fresh account so duplicate checks do not see earlier uploads. The runner uploads, waits for extraction, and writes `summary.md` and `results.csv`; re-running with the same `--out` folder only polls and scores what is already on the server, so it will not pick up a code change (reprocess the invoices for that). The committed results are in `benchmark/results_seed11/`. At the free Groq tier (about 200K tokens a day) a full 100-invoice run takes more than one day, and invoices that hit the cap wait and finish on their own.

The stress set is generated the same way:

```bash
python benchmark/generate_stress_set.py --out benchmark/benchmark_dataset_stress --seed 21
```

## Layout

```
backend/app/api/        FastAPI routes (auth, invoices, bank transactions, reconciliation, reminders, audit)
backend/app/services/   extraction, text layer, LLM verification and quota, duplicate rules, validation, grounding
backend/app/tasks.py    the Celery extraction task
backend/tests/          unit tests (run in CI)
benchmark/              invoice and stress-set generators, benchmark runner, committed results
```

## Known limitations and next steps

- **No real-invoice or real bank-statement validation yet.** This is the biggest open gap.
- **No frontend.** The product is API-only; reviewing the exception queue currently means using the API.
- **A layout that prints "Bill To" before the supplier details** leaves the supplier GSTIN unresolved, so the invoice goes to review (the safe outcome, but a wrong one). Found on the synthetic stress set; not yet seen on a real invoice.
- **The grounding check is a substring match on collapsed text**, so a dropped leading digit in a date (8 read for 18) can still pass. It needs word-boundary matching on the uncollapsed text.
- **Each quota retry repeats OCR.** Heavy scans that wait through many deferrals redo the whole OCR each time. Storing the OCR output with the deferral would remove that.
- **Retries stall while Docker or the host machine is asleep**; messages are redelivered on restart. There is no scheduled sweeper, so stuck invoices are recovered by calling the bulk reprocess endpoint.
- **English-language invoices only**, and throughput is bounded by a single worker and the LLM quota.
- No failure alerting yet.