# Benchmark summary

Generated 2026-10-11 10:22. **Synthetic** invoices (4 layouts, 4 media/degradation types): scores here show how the pipeline behaves on these templates, not on arbitrary real-world invoices.

- Invoices in dataset: 100
- Scored (extraction finished): 100
- Failed / timed out / errored: 0

## Field accuracy (overall)

| Field | Correct | Accuracy |
|---|---|---|
| supplier_name | 38 | 38.0% |
| supplier_gstin | 64 | 64.0% |
| invoice_number | 56 | 56.0% |
| invoice_date | 36 | 36.0% |
| payment_terms | 48 | 48.0% |
| subtotal | 45 | 45.0% |
| cgst | 85 | 85.0% |
| sgst | 84 | 84.0% |
| igst | 76 | 76.0% |
| total | 69 | 69.0% |

**Line items:** recall 40.3% (153/380 true items matched on amount+description), precision 96.2%; invoices with exactly the right item count: 39.0%.

## Straight-through quality

- Invoices with **every headline field correct**: 27/100 (27.0%)
- **Silent errors** (some field wrong but status `extracted`, i.e. not sent to review): 2/73 of wrong invoices (2.7%). This is the dangerous number.
- **Unnecessary reviews** (all fields correct but sent to `needs_review`): 3/27 (11.1%)
- Wrong GSTINs caught by the checksum flag: 10/36
- Wrong amounts caught by the totals-reconcile flag: 16/66 (an error that still adds up cannot be caught this way)
- **False duplicate flags** (every invoice here is unique): 7/100 (7.0%)
- Final status mix: extracted=26, needs_review=74

## By medium

| Medium | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| digital_pdf | 40 | 27.5% | 27.5% | 82.5% | 57.5% | 30.0% | 50.0% | 90.0% | 87.5% | 62.5% | 57.5% |
| jpeg_photo | 25 | 16.0% | 36.0% | 32.0% | 44.0% | 28.0% | 32.0% | 72.0% | 72.0% | 80.0% | 84.0% |
| png | 15 | 40.0% | 40.0% | 100.0% | 66.7% | 40.0% | 46.7% | 86.7% | 86.7% | 93.3% | 66.7% |
| scan_pdf | 20 | 30.0% | 60.0% | 40.0% | 60.0% | 55.0% | 50.0% | 90.0% | 90.0% | 85.0% | 75.0% |

## By degradation

| Degradation | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| clean | 48 | 27.1% | 27.1% | 85.4% | 60.4% | 29.2% | 47.9% | 89.6% | 87.5% | 66.7% | 60.4% |
| heavy | 25 | 0.0% | 40.0% | 8.0% | 24.0% | 28.0% | 20.0% | 68.0% | 68.0% | 76.0% | 68.0% |
| mild | 27 | 51.9% | 55.6% | 77.8% | 77.8% | 55.6% | 63.0% | 92.6% | 92.6% | 92.6% | 85.2% |

## By layout

| Layout | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| L1 | 25 | 24.0% | 40.0% | 60.0% | 72.0% | 32.0% | 32.0% | 76.0% | 76.0% | 64.0% | 52.0% |
| L2 | 25 | 20.0% | 36.0% | 84.0% | 36.0% | 36.0% | 32.0% | 92.0% | 92.0% | 84.0% | 40.0% |
| L3 | 25 | 32.0% | 36.0% | 56.0% | 32.0% | 36.0% | 80.0% | 72.0% | 72.0% | 64.0% | 88.0% |
| L4 | 25 | 32.0% | 40.0% | 56.0% | 84.0% | 40.0% | 36.0% | 100.0% | 96.0% | 92.0% | 96.0% |

## By tax type

| Tax type | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| inter | 52 | 25.0% | 32.7% | 76.9% | 50.0% | 30.8% | 50.0% | 100.0% | 100.0% | 53.8% | 63.5% |
| intra | 48 | 29.2% | 43.8% | 50.0% | 62.5% | 41.7% | 39.6% | 68.8% | 66.7% | 100.0% | 75.0% |
