# Benchmark summary

Generated 2026-10-10 21:57. **Synthetic** invoices (4 layouts, 4 media/degradation types): scores here show how the pipeline behaves on these templates, not on arbitrary real-world invoices.

- Invoices in dataset: 20
- Scored (extraction finished): 16
- Failed / timed out / errored: 4

## Field accuracy (overall)

| Field | Correct | Accuracy |
|---|---|---|
| supplier_name | 15 | 93.8% |
| supplier_gstin | 10 | 62.5% |
| invoice_number | 13 | 81.2% |
| invoice_date | 15 | 93.8% |
| payment_terms | 15 | 93.8% |
| subtotal | 14 | 87.5% |
| cgst | 15 | 93.8% |
| sgst | 15 | 93.8% |
| igst | 16 | 100.0% |
| total | 15 | 93.8% |

**Line items:** recall 92.9% (52/56 true items matched on amount+description), precision 94.5%; invoices with exactly the right item count: 93.8%.

## Straight-through quality

- Invoices with **every headline field correct**: 9/16 (56.2%)
- **Silent errors** (some field wrong but status `extracted`, i.e. not sent to review): 0/7 of wrong invoices (0.0%). This is the dangerous number.
- **Unnecessary reviews** (all fields correct but sent to `needs_review`): 3/9 (33.3%)
- Wrong GSTINs caught by the checksum flag: 2/6
- Wrong amounts caught by the totals-reconcile flag: 1/2 (an error that still adds up cannot be caught this way)
- **False duplicate flags** (every invoice here is unique): 7/16 (43.8%)
- Final status mix: extracted=6, needs_review=10

## By medium

| Medium | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| digital_pdf | 4 | 75.0% | 100.0% | 75.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| jpeg_photo | 3 | 33.3% | 66.7% | 66.7% | 66.7% | 66.7% | 33.3% | 66.7% | 66.7% | 100.0% | 66.7% |
| png | 4 | 50.0% | 100.0% | 50.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| scan_pdf | 5 | 60.0% | 100.0% | 60.0% | 60.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |

## By degradation

| Degradation | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| clean | 5 | 80.0% | 100.0% | 80.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| heavy | 3 | 0.0% | 100.0% | 33.3% | 33.3% | 100.0% | 66.7% | 100.0% | 100.0% | 100.0% | 100.0% |
| mild | 8 | 62.5% | 87.5% | 62.5% | 87.5% | 87.5% | 87.5% | 87.5% | 87.5% | 100.0% | 87.5% |

## By layout

| Layout | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| L1 | 5 | 60.0% | 100.0% | 60.0% | 80.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| L2 | 3 | 33.3% | 100.0% | 66.7% | 66.7% | 100.0% | 66.7% | 100.0% | 100.0% | 100.0% | 100.0% |
| L3 | 4 | 25.0% | 75.0% | 25.0% | 75.0% | 75.0% | 75.0% | 75.0% | 75.0% | 100.0% | 75.0% |
| L4 | 4 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |

## By tax type

| Tax type | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| inter | 6 | 66.7% | 100.0% | 66.7% | 83.3% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| intra | 10 | 50.0% | 90.0% | 60.0% | 80.0% | 90.0% | 80.0% | 90.0% | 90.0% | 100.0% | 90.0% |

## Failures

- `inv_002_L2_scan_pdf_mild.pdf`: timed out after 600s (status processing)
- `inv_003_L3_jpeg_photo_heavy.jpg`: timed out after 600s (status processing)
- `inv_004_L4_digital_pdf_clean.pdf`: timed out after 600s (status processing)
- `inv_006_L2_scan_pdf_heavy.pdf`: timed out after 600s (status processing)