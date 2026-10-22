"""Regression tests built from REAL PaddleOCR output captured from the benchmark (inv_040, clean digital PDF)."""
import sys, types
for _name in ("paddleocr", "pdf2image"):
    try:
        __import__(_name)
    except ImportError:
        m = types.ModuleType(_name); m.PaddleOCR = object; m.convert_from_bytes = lambda *a, **k: []
        sys.modules[_name] = m
from app.services.ocr_extraction import _heuristic_extract
from app.services.grounding import is_grounded

INV_040 = ["Singh Agencies Pvt Ltd", "Tax Invoice", "99, Industrial E state, Mumbai, Maharashtra", "GSTIN/UIN 27TF BHR 7199T1Z4",
           "Ph: 9370578414 Email: accounts@ singh.in", " Invoice No.", "079929", "Bill To:", "Dated", "11-May-26",
           "Nimbus Retail P vt Ltd.", "Mode/Terms of Payment", "30 days from invoice date", "Nagpur, Maharashtra",
           "GSTIN/UIN 27LENBC8779D1ZM", "Sr", "Description", "HSN", "Qty", "Rate", "Amount", "1", "Cotton Fabric (per m).", "5208",
           "22", "107.15", "2,357.30", "2", "Steel Rod 12mm (per kg)", "7214", "22", "60.69", "1,335.18", "3", "O ffice Chair", "9401",
           "22", "3,695.48", "81,300.56", "Taxable Value", "84,993.04", "Output CGST", "7,649.37", "Output SGST", "7,649.37", "Total",
           "1,00,291.78", "Bank: SB1 A/c No: 53595521486 IFSC: HDFC0001234", "Subject to local jurisdiction. This is a computer generated invoice."]


def extract(lines):
    return _heuristic_extract([(t, 0.97) for t in lines])


def test_gstin_split_by_ocr_spaces_and_fused_to_label_is_recovered():
    e = extract(INV_040)
    assert e["supplier_gstin"]["value"] == "27TFBHR7199T1Z4"          # was missing
    assert e["buyer_gstins"]["value"] == ["27LENBC8779D1ZM"]            # and the buyer's stays out of the supplier field


def test_rest_of_invoice_from_real_ocr():
    e = extract(INV_040)
    assert e["invoice_number"]["value"] == "079929"
    assert e["subtotal_amount"]["value"] == "84993.04" and e["cgst_amount"]["value"] == "7649.37"
    assert e["sgst_amount"]["value"] == "7649.37" and e["total_amount"]["value"] == "1,00,291.78".replace(",", "")


def test_values_are_grounded_in_noisy_real_ocr_text():                 # OCR split words: grounding must not false-alarm
    text = " ".join(INV_040)
    assert is_grounded("supplier_name", "Singh Agencies Pvt Ltd", text) is True
    assert is_grounded("supplier_gstin", "27TFBHR7199T1Z4", text) is True
    assert is_grounded("invoice_number", "079929", text) is True
    assert is_grounded("invoice_date", "2026-05-11", text) is True


def test_label_glued_to_gstin_without_any_space():
    e = extract(["Supplier Ltd", "GSTIN/UIN27TFBHR7199T1Z4", "Bill To:", "GSTIN/UIN27LENBC8779D1ZM", "Total 100.00"])
    assert e["supplier_gstin"]["value"] == "27TFBHR7199T1Z4"
    