# Benchmark summary

Generated 2026-10-16 16:19. **Synthetic** invoices (4 layouts, 4 media/degradation types): scores here show how the pipeline behaves on these templates, not on arbitrary real-world invoices.

- Invoices in dataset: 8
- Scored (extraction finished): 8
- Failed / timed out / errored: 0

## Field accuracy (overall)

| Field | Correct | Accuracy |
|---|---|---|
| supplier_name | 8 | 100.0% |
| supplier_gstin | 6 | 75.0% |
| invoice_number | 7 | 87.5% |
| invoice_date | 8 | 100.0% |
| payment_terms | 8 | 100.0% |
| subtotal | 7 | 87.5% |
| cgst | 7 | 87.5% |
| sgst | 7 | 87.5% |
| igst | 8 | 100.0% |
| total | 8 | 100.0% |

**Line items:** recall 96.6% (28/29 true items matched on amount+description), precision 96.6%; invoices with exactly the right item count: 100.0%.

## Straight-through quality

- Invoices with **every headline field correct**: 6/8 (75.0%)
- **Silent errors** (some field wrong but status `extracted`, i.e. not sent to review): 0/2 of wrong invoices (0.0%). This is the dangerous number.
- **Unnecessary reviews** (all fields correct but sent to `needs_review`): 1/6 (16.7%)
- Wrong GSTINs caught by the checksum flag: 2/2
- Wrong amounts caught by the totals-reconcile flag: 2/2 (an error that still adds up cannot be caught this way)
- **False duplicate flags** (every invoice here is unique): 0/8 (0.0%)
- Final status mix: extracted=5, needs_review=3

## By medium

| Medium | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| digital_pdf | 3 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| jpeg_photo | 2 | 50.0% | 100.0% | 50.0% | 50.0% | 100.0% | 50.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| png | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| scan_pdf | 2 | 50.0% | 100.0% | 50.0% | 100.0% | 100.0% | 100.0% | 50.0% | 50.0% | 100.0% | 100.0% |

## By degradation

| Degradation | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| clean | 3 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| heavy | 2 | 0.0% | 100.0% | 0.0% | 50.0% | 100.0% | 50.0% | 50.0% | 50.0% | 100.0% | 100.0% |
| mild | 3 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |

## By layout

| Layout | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| L1 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| L2 | 3 | 33.3% | 100.0% | 33.3% | 66.7% | 100.0% | 66.7% | 66.7% | 66.7% | 100.0% | 100.0% |
| L3 | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| L4 | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |

## By tax type

| Tax type | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| inter | 3 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| intra | 5 | 60.0% | 100.0% | 60.0% | 80.0% | 100.0% | 80.0% | 80.0% | 80.0% | 100.0% | 100.0% |
