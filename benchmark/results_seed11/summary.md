# Benchmark summary

Generated 2026-10-25 14:53. **Synthetic** invoices (4 layouts, 4 media/degradation types): scores here show how the pipeline behaves on these templates, not on arbitrary real-world invoices.

- Invoices in dataset: 100
- Scored (extraction finished): 100
- Failed / timed out / errored: 0

## Field accuracy (overall)

| Field | Correct | Accuracy |
|---|---|---|
| supplier_name | 100 | 100.0% |
| supplier_gstin | 78 | 78.0% |
| invoice_number | 91 | 91.0% |
| invoice_date | 93 | 93.0% |
| payment_terms | 100 | 100.0% |
| subtotal | 94 | 94.0% |
| cgst | 98 | 98.0% |
| sgst | 98 | 98.0% |
| igst | 99 | 99.0% |
| total | 99 | 99.0% |

**Line items:** recall 99.1% (333/336 true items matched on amount+description), precision 99.1%; invoices with exactly the right item count: 100.0%.

## Straight-through quality

- Invoices with **every headline field correct**: 75/100 (75.0%)
- **Silent errors** (some field wrong but status `extracted`, i.e. not sent to review): 0/25 of wrong invoices (0.0%). This is the dangerous number.
- **Unnecessary reviews** (all fields correct but sent to `needs_review`): 1/75 (1.3%)
- Wrong GSTINs caught by the checksum flag: 20/22
- Wrong amounts caught by the totals-reconcile flag: 6/7 (an error that still adds up cannot be caught this way)
- **False duplicate flags** (every invoice here is unique): 0/100 (0.0%)
- Final status mix: extracted=74, needs_review=26

## By medium

| Medium | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| digital_pdf | 40 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| jpeg_photo | 25 | 40.0% | 100.0% | 44.0% | 84.0% | 80.0% | 92.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| png | 15 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| scan_pdf | 20 | 50.0% | 100.0% | 60.0% | 75.0% | 90.0% | 80.0% | 90.0% | 90.0% | 95.0% | 95.0% |

## By degradation

| Degradation | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| clean | 48 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| heavy | 25 | 0.0% | 100.0% | 12.0% | 64.0% | 72.0% | 76.0% | 92.0% | 92.0% | 96.0% | 96.0% |
| mild | 27 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |

## By layout

| Layout | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| L1 | 25 | 84.0% | 100.0% | 88.0% | 96.0% | 92.0% | 96.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| L2 | 25 | 72.0% | 100.0% | 76.0% | 88.0% | 88.0% | 92.0% | 96.0% | 96.0% | 100.0% | 100.0% |
| L3 | 25 | 80.0% | 100.0% | 80.0% | 96.0% | 96.0% | 96.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| L4 | 25 | 64.0% | 100.0% | 68.0% | 84.0% | 96.0% | 92.0% | 96.0% | 96.0% | 96.0% | 96.0% |

## By tax type

| Tax type | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| inter | 50 | 78.0% | 100.0% | 80.0% | 90.0% | 92.0% | 100.0% | 100.0% | 100.0% | 98.0% | 98.0% |
| intra | 50 | 72.0% | 100.0% | 76.0% | 92.0% | 94.0% | 88.0% | 96.0% | 96.0% | 100.0% | 100.0% |
