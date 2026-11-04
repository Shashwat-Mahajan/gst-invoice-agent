# Benchmark summary

Generated 2026-11-05 02:09. **Synthetic** invoices (4 layouts, 4 media/degradation types): scores here show how the pipeline behaves on these templates, not on arbitrary real-world invoices.

- Invoices in dataset: 20
- Scored (extraction finished): 20
- Failed / timed out / errored: 0

## Field accuracy (overall)

| Field | Correct | Accuracy |
|---|---|---|
| supplier_name | 20 | 100.0% |
| supplier_gstin | 19 | 95.0% |
| invoice_number | 20 | 100.0% |
| invoice_date | 20 | 100.0% |
| payment_terms | 20 | 100.0% |
| subtotal | 20 | 100.0% |
| cgst | 20 | 100.0% |
| sgst | 20 | 100.0% |
| igst | 20 | 100.0% |
| total | 20 | 100.0% |

**Line items:** recall 100.0% (57/57 true items matched on amount+description), precision 100.0%; invoices with exactly the right item count: 100.0%.

## Straight-through quality

- Invoices with **every headline field correct**: 19/20 (95.0%)
- **Silent errors** (some field wrong but status `extracted`, i.e. not sent to review): 0/1 of wrong invoices (0.0%). This is the dangerous number.
- **Unnecessary reviews** (all fields correct but sent to `needs_review`): 0/19 (0.0%)
- Wrong GSTINs caught by the checksum flag: 0/1
- Wrong amounts caught by the totals-reconcile flag: 0/0 (an error that still adds up cannot be caught this way)
- **False duplicate flags** (every invoice here is unique): 0/20 (0.0%)
- Final status mix: extracted=19, needs_review=1

## By medium

| Medium | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| digital_pdf | 15 | 93.3% | 100.0% | 93.3% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| jpeg_photo | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| png | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| scan_pdf | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |

## By degradation

| Degradation | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| clean | 15 | 93.3% | 100.0% | 93.3% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| mild | 5 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |

## By layout

| Layout | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S10 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S11 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S12 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S13 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S14 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S15 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S16 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S17 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S18 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S19 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S2 | 1 | 0.0% | 100.0% | 0.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S20 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S3 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S4 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S5 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S6 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S7 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S8 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| S9 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |

## By tax type

| Tax type | n | All headline correct | supplier_name | supplier_gstin | invoice_number | invoice_date | subtotal | cgst | sgst | igst | total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| inter | 7 | 85.7% | 100.0% | 85.7% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| intra | 13 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
