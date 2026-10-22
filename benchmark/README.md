# Invoice extraction benchmark (synthetic, 100 documents)

Files
- `benchmark_dataset.zip` - 100 invoices (60 PDF, 15 PNG, 25 JPEG) + `ground_truth.json` (correct values for every file)
- `run_benchmark.py` - uploads them to your running API, waits for extraction, scores against ground truth
- `generate_invoices.py` - regenerates the same dataset (seed 42) or a different one (`--seed 7 --count 200`); optional

## Run it (Windows, from D:\gst-agent)
1. `mkdir benchmark`, copy these files in, unzip `benchmark_dataset.zip` there so you have `benchmark\benchmark_dataset\ground_truth.json`.
2. `pip install requests`
3. **Use a separate benchmark account**, not `you@example.com`. In Swagger call `POST /auth/register` (fill the body Swagger shows) with a new email, e.g. `bench@example.com`. This keeps 100 test invoices out of your real org's exception queue.
4. Make sure the stack is up (`docker compose ps`), then smoke-test with 5 files:
   ```
   cd benchmark
   python run_benchmark.py --email bench@example.com --password YOURPASSWORD --limit 5
   ```
5. Full run (leave it going; 100 invoices through OCR + Groq can take 20-60+ minutes):
   ```
   python run_benchmark.py --email bench@example.com --password YOURPASSWORD --delay 5 --timeout 400
   ```
   If Groq rate-limits you, you'll see timeouts in the Failures list: raise `--delay`. Re-running resumes from `benchmark_results\uploaded.json` and only re-polls.
6. Read `benchmark_results\summary.md`; per-invoice detail is in `results.csv` (predicted vs true for every field).

Do NOT re-run with `--reupload` on the same account: the duplicate detector will (correctly) flag the repeats and distort the false-duplicate metric. Use a fresh account.

## What the numbers mean
- **Field accuracy**: per field, normalized comparison (name ignores case/punctuation/"Pvt Ltd"; GSTIN and invoice number ignore spaces/dashes/case; money exact to the paisa; payment terms compared by days, so "Net 30" = "30 days").
- **Silent errors**: invoice has at least one wrong headline field but was NOT sent to review. The number that matters most for a finance product.
- **Unnecessary reviews**: everything correct but sent to review (costs reviewer time, not money).
- **Checksum / totals flags**: how many wrong GSTINs and wrong amounts the free validators caught.
- **False duplicate flags**: all 100 invoices are unique, so any exact/near flag is a false positive. First real data on your untuned 0.15 similarity threshold.

## Honest limits
- Synthetic: 4 clean-ish templates with a standard font. Treat results as "behavior on these layouts", not general real-world accuracy. For a headline number, add 20-30 real invoices with hand-written ground truth in the same `ground_truth.json` format.
- This measures the whole pipeline (OCR + LLM verification together). It cannot show how much the LLM adds, because the pipeline merges the two passes. A with/without comparison needs a switch in `tasks.py` to skip the LLM pass.
- Line items are scored on amount + fuzzy description match, not on quantity/HSN/unit price.
