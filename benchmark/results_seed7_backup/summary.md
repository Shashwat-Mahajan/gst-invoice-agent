# Benchmark summary

Generated 2026-10-15 21:21. **Synthetic** invoices (4 layouts, 4 media/degradation types): scores here show how the pipeline behaves on these templates, not on arbitrary real-world invoices.

- Invoices in dataset: 100
- Scored (extraction finished): 100
- Failed / timed out / errored: 0

## Field accuracy (overall)

| Field | Correct | Accuracy |
|---|---|---|
| supplier_name | 90 | 90.0% |
| supplier_gstin | 79 | 79.0% |
| invoice_number | 93 | 93.0% |
| invoice_date | 85 | 85.0% |
| payment_terms | 92 | 92.0% |
| subtotal | 95 | 95.0% |
| cgst | 95 | 95.0% |
| sgst | 95 | 95.0% |
| igst | 96 | 96.0% |
| total | 97 | 97.0% |

**Line items:** recall 90.6% (345/381 true items matched on amount+description), precision 98.0%; invoices with exactly the right item count: 92.0%.

## Straight-through quality

- Invoices with **every headline field correct**: 68/100 (68.0%)
- **Silent errors** (some field wrong but status `extracted`, i.e. not sent to review): 1/32 of wrong invoices (3.1%). This is the dangerous number.
- **Unnecessary reviews** (all fields correct but sent to `needs_review`): 9/68 (13.2%)
- Wrong GSTINs caught by the checksum flag: 19/21
- Wrong amounts caught by the totals-reconcile flag: 5/9 (an error that still adds up cannot be caught this way)
- **False duplicate flags** (every invoice here is unique): 12/100 (12.0%)
- Final status mix: extracted=60, needs_review=40

## By medium

| Medium | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| digital_pdf | 40 | 85.0% | 92.5% | 100.0% | 95.0% | 87.5% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| jpeg_photo | 25 | 44.0% | 88.0% | 52.0% | 92.0% | 84.0% | 88.0% | 92.0% | 92.0% | 92.0% | 96.0% |
| png | 15 | 93.3% | 93.3% | 100.0% | 100.0% | 93.3% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| scan_pdf | 20 | 45.0% | 85.0% | 55.0% | 85.0% | 75.0% | 90.0% | 85.0% | 85.0% | 90.0% | 90.0% |

## By degradation

| Degradation | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| clean | 48 | 87.5% | 93.8% | 100.0% | 95.8% | 89.6% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| heavy | 25 | 8.0% | 84.0% | 16.0% | 80.0% | 72.0% | 80.0% | 80.0% | 80.0% | 84.0% | 88.0% |
| mild | 27 | 88.9% | 88.9% | 100.0% | 100.0% | 88.9% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |

## By layout

| Layout | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| L1 | 25 | 72.0% | 96.0% | 80.0% | 92.0% | 92.0% | 100.0% | 96.0% | 96.0% | 96.0% | 96.0% |
| L2 | 25 | 64.0% | 88.0% | 76.0% | 88.0% | 76.0% | 84.0% | 84.0% | 84.0% | 92.0% | 92.0% |
| L3 | 25 | 64.0% | 84.0% | 76.0% | 96.0% | 88.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| L4 | 25 | 72.0% | 92.0% | 84.0% | 96.0% | 84.0% | 96.0% | 100.0% | 100.0% | 96.0% | 100.0% |

## By tax type

| Tax type | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| inter | 53 | 69.8% | 92.5% | 77.4% | 96.2% | 86.8% | 98.1% | 96.2% | 96.2% | 92.5% | 98.1% |
| intra | 47 | 66.0% | 87.2% | 80.9% | 89.4% | 83.0% | 91.5% | 93.6% | 93.6% | 100.0% | 95.7% |
