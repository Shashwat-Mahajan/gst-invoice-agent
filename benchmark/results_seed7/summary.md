# Benchmark summary

Generated 2026-10-23 12:54. **Synthetic** invoices (4 layouts, 4 media/degradation types): scores here show how the pipeline behaves on these templates, not on arbitrary real-world invoices.

- Invoices in dataset: 100
- Scored (extraction finished): 100
- Failed / timed out / errored: 0

## Field accuracy (overall)

| Field | Correct | Accuracy |
|---|---|---|
| supplier_name | 98 | 98.0% |
| supplier_gstin | 79 | 79.0% |
| invoice_number | 96 | 96.0% |
| invoice_date | 95 | 95.0% |
| payment_terms | 100 | 100.0% |
| subtotal | 97 | 97.0% |
| cgst | 96 | 96.0% |
| sgst | 96 | 96.0% |
| igst | 96 | 96.0% |
| total | 99 | 99.0% |

**Line items:** recall 97.9% (373/381 true items matched on amount+description), precision 97.9%; invoices with exactly the right item count: 100.0%.

## Straight-through quality

- Invoices with **every headline field correct**: 77/100 (77.0%)
- **Silent errors** (some field wrong but status `extracted`, i.e. not sent to review): 0/23 of wrong invoices (0.0%). This is the dangerous number.
- **Unnecessary reviews** (all fields correct but sent to `needs_review`): 9/77 (11.7%)
- Wrong GSTINs caught by the checksum flag: 21/21
- Wrong amounts caught by the totals-reconcile flag: 6/8 (an error that still adds up cannot be caught this way)
- **False duplicate flags** (every invoice here is unique): 11/100 (11.0%)
- Final status mix: extracted=68, needs_review=32

## By medium

| Medium | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| digital_pdf | 40 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| jpeg_photo | 25 | 48.0% | 96.0% | 52.0% | 92.0% | 92.0% | 92.0% | 96.0% | 96.0% | 92.0% | 100.0% |
| png | 15 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| scan_pdf | 20 | 50.0% | 95.0% | 55.0% | 90.0% | 85.0% | 95.0% | 85.0% | 85.0% | 90.0% | 95.0% |

## By degradation

| Degradation | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| clean | 48 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| heavy | 25 | 8.0% | 92.0% | 16.0% | 84.0% | 80.0% | 88.0% | 84.0% | 84.0% | 84.0% | 96.0% |
| mild | 27 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |

## By layout

| Layout | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| L1 | 25 | 80.0% | 100.0% | 80.0% | 96.0% | 96.0% | 100.0% | 96.0% | 96.0% | 96.0% | 96.0% |
| L2 | 25 | 72.0% | 100.0% | 76.0% | 92.0% | 92.0% | 92.0% | 88.0% | 88.0% | 92.0% | 100.0% |
| L3 | 25 | 72.0% | 92.0% | 76.0% | 100.0% | 96.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| L4 | 25 | 84.0% | 100.0% | 84.0% | 96.0% | 96.0% | 96.0% | 100.0% | 100.0% | 96.0% | 100.0% |

## By tax type

| Tax type | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| inter | 53 | 75.5% | 98.1% | 77.4% | 96.2% | 92.5% | 98.1% | 96.2% | 96.2% | 92.5% | 98.1% |
| intra | 47 | 78.7% | 97.9% | 80.9% | 95.7% | 97.9% | 95.7% | 95.7% | 95.7% | 100.0% | 100.0% |
