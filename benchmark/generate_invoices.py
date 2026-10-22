#!/usr/bin/env python
"""Synthetic GST invoice benchmark generator (seeded -> reproducible).

Creates N invoices (default 100) as PDFs / scanned PDFs / PNGs / phone-photo-style JPEGs,
plus ground_truth.json with the exact correct values for every file.

Variety on purpose: 4 layouts with different field labels, intra-state (CGST+SGST) and
inter-state (IGST) tax, 1-6 line items, several date and payment-term formats, a buyer
GSTIN printed next to the supplier's (so extractors can grab the wrong one), bank-detail
noise, and 3 degradation levels.

    pip install reportlab pymupdf pillow numpy
    python generate_invoices.py --out benchmark_dataset --count 100 --seed 42
"""
import argparse, io, json, random
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

try:
    import pymupdf  # PyMuPDF >= 1.24.3
except ImportError:
    import fitz as pymupdf
import numpy as np
from PIL import Image, ImageFilter, ImageEnhance
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor, black
from reportlab.pdfgen import canvas

Q = Decimal("0.01")
CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
STATES = {"27": "Maharashtra", "29": "Karnataka", "07": "Delhi", "33": "Tamil Nadu",
          "24": "Gujarat", "36": "Telangana", "09": "Uttar Pradesh", "19": "West Bengal"}
CITIES = {"27": ["Nagpur", "Pune", "Mumbai"], "29": ["Bengaluru", "Mysuru"], "07": ["New Delhi"],
          "33": ["Chennai", "Coimbatore"], "24": ["Ahmedabad", "Surat"], "36": ["Hyderabad"],
          "09": ["Lucknow", "Noida"], "19": ["Kolkata"]}
NAME_A = ["Verma", "Sharma", "Patel", "Iyer", "Reddy", "Gupta", "Mehta", "Nair", "Khan", "Joshi",
          "Singh", "Desai", "Bose", "Kulkarni", "Rao", "Chopra", "Banerjee", "Shah", "Pillai", "Kapoor"]
NAME_B = ["Electronics", "Traders", "Industries", "Enterprises", "Logistics", "Packaging", "Steel Works",
          "Textiles", "Foods", "Hardware", "Chemicals", "Agencies", "Solutions", "Plastics"]
SUFFIX = ["Pvt Ltd", "Pvt. Ltd.", "Private Limited", "& Co.", "LLP", "Ltd"]
CATALOG = [("LED Panel Light 18W", "9405", 250, 900), ("Copper Wire 2.5mm (100m)", "7408", 1800, 4200),
           ("Corrugated Box 5-ply", "4819", 35, 90), ("Industrial Bearing 6204", "8482", 120, 480),
           ("Cotton Fabric (per m)", "5208", 90, 260), ("Packing Tape 48mm", "3919", 40, 110),
           ("Steel Rod 12mm (per kg)", "7214", 58, 82), ("Printer Toner Cartridge", "8443", 2200, 5800),
           ("Safety Helmet", "6506", 180, 420), ("Transport Charges", "9965", 1500, 9000),
           ("Plastic Container 20L", "3923", 150, 380), ("Lubricant Oil 5L", "2710", 700, 1900),
           ("Office Chair", "9401", 3200, 8200), ("Laptop Bag", "4202", 700, 2200)]
TERMS = [("Net 30", 30), ("Net 15 days", 15), ("Payable within 45 days", 45), ("Due on receipt", 0),
         ("30 days from invoice date", 30), ("Net 60", 60), (None, None)]
BUYER_NAME, BUYER_STATE = "Nimbus Retail Pvt Ltd", "27"

LAYOUTS = {
    "L1": dict(title="TAX INVOICE", inv="Invoice No:", date="Invoice Date:", terms="Payment Terms:", gstin="GSTIN:",
               datefmt="%d/%m/%Y", sub="Sub Total", total="Grand Total", cgst="CGST @{r}%", sgst="SGST @{r}%", igst="IGST @{r}%"),
    "L2": dict(title="TAX INVOICE", inv="Bill No.", date="Date of Issue", terms="Terms", gstin="GST No.",
               datefmt="%d-%b-%Y", sub="Taxable Value", total="Total Amount", cgst="CGST ({r}%)", sgst="SGST ({r}%)", igst="IGST ({r}%)"),
    "L3": dict(title="INVOICE", inv="Inv #", date="Dated", terms="Terms", gstin="GSTIN/UIN",
               datefmt="%d %B %Y", sub="Subtotal", total="TOTAL", cgst="CGST {r}%", sgst="SGST {r}%", igst="IGST {r}%"),
    "L4": dict(title="Tax Invoice", inv="Invoice No.", date="Dated", terms="Mode/Terms of Payment", gstin="GSTIN/UIN",
               datefmt="%d-%b-%y", sub="Taxable Value", total="Total", cgst="Output CGST", sgst="Output SGST", igst="Output IGST"),
}


def gstin_checksum(first14: str) -> str:
    s = 0
    for i, ch in enumerate(first14):
        p = CHARSET.index(ch) * (1 if i % 2 == 0 else 2)
        s += p // 36 + p % 36
    return CHARSET[(36 - s % 36) % 36]


def make_gstin(rng, state):
    pan = "".join(rng.choice("ABCDEFGHJKLMNPRSTUVW") for _ in range(5)) + f"{rng.randint(0, 9999):04d}" + rng.choice("ABCDEFGHJKLMNPRSTUVW")
    base = state + pan + "1Z"
    return base + gstin_checksum(base)


def inr(d: Decimal) -> str:
    whole, frac = f"{abs(d):.2f}".split(".")
    if len(whole) > 3:
        head, tail, parts = whole[:-3], whole[-3:], []
        while len(head) > 2:
            parts.insert(0, head[-2:]); head = head[:-2]
        if head: parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return f"{whole}.{frac}"


def make_invoice(rng, used, idx):
    while True:
        state = BUYER_STATE if rng.random() < 0.4 else rng.choice(list(STATES))
        name = f"{rng.choice(NAME_A)} {rng.choice(NAME_B)} {rng.choice(SUFFIX)}"
        gstin = make_gstin(rng, state)
        fmt = rng.choice(["INV-2026-{:05d}", "GST/26-27/{:04d}", "SI/{:04d}", "A-{:04d}", "{:06d}"])
        number = fmt.format(rng.randint(1, 99999))
        d = date(2026, 4, 1) + timedelta(days=rng.randint(0, 190))
        rate = rng.choice([5, 12, 18, 18, 18, 28])
        items = []
        for desc, hsn, lo, hi in rng.sample(CATALOG, rng.randint(1, 6)):
            qty = rng.randint(1, 40)
            price = Decimal(rng.randint(lo * 100, hi * 100)) / 100
            items.append(dict(description=desc, hsn_code=hsn, quantity=qty, unit_price=price.quantize(Q),
                              amount=(price * qty).quantize(Q)))
        sub = sum((i["amount"] for i in items), Decimal("0")).quantize(Q)
        intra = state == BUYER_STATE
        half = (sub * Decimal(rate) / 200).quantize(Q, ROUND_HALF_UP)
        full = (sub * Decimal(rate) / 100).quantize(Q, ROUND_HALF_UP)
        cgst, sgst, igst = (half, half, Decimal("0.00")) if intra else (Decimal("0.00"), Decimal("0.00"), full)
        total = (sub + cgst + sgst + igst).quantize(Q)
        key = (gstin, number, total)
        if key in used or any(u[1] == name for u in used):
            continue
        used.add(key)
        terms, days = rng.choice(TERMS)
        return dict(supplier_name=name, supplier_gstin=gstin, supplier_state=state, supplier_city=rng.choice(CITIES[state]),
                    invoice_number=number, invoice_date=d, payment_terms=terms, payment_terms_days=days, rate=rate,
                    intra=intra, line_items=items, subtotal=sub, cgst=cgst, sgst=sgst, igst=igst, total=total,
                    buyer_gstin=make_gstin(random.Random(7), BUYER_STATE))


def draw_pdf(inv, lay_key, rng) -> bytes:
    L = LAYOUTS[lay_key]
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    W, H = A4
    left = 40 if lay_key != "L3" else 60
    right = W - 40 if lay_key != "L3" else W - 60
    accent = HexColor({"L1": "#1f3a5f", "L2": "#0b6e4f", "L3": "#444444", "L4": "#000000"}[lay_key])
    y = H - 50
    c.setFillColor(accent); c.setFont("Helvetica-Bold", 20 if lay_key != "L3" else 16)
    c.drawString(left, y, inv["supplier_name"])
    c.setFillColor(black); c.setFont("Helvetica", 9)
    y -= 15; c.drawString(left, y, f"{rng.randint(1, 250)}, {rng.choice(['MIDC Road', 'Station Road', 'Industrial Estate', 'Ring Road'])}, {inv['supplier_city']}, {STATES[inv['supplier_state']]}")
    y -= 13; c.drawString(left, y, f"{L['gstin']} {inv['supplier_gstin']}")
    y -= 13; c.drawString(left, y, f"Ph: 9{rng.randint(100000000, 999999999)}   Email: accounts@{inv['supplier_name'].split()[0].lower()}.in")
    c.setFont("Helvetica-Bold", 14); c.drawRightString(right, H - 50, L["title"])
    y -= 30
    c.setFont("Helvetica-Bold", 9); c.drawString(left, y, "Bill To:")
    c.setFont("Helvetica", 9)
    y -= 13; c.drawString(left, y, BUYER_NAME)
    y -= 13; c.drawString(left, y, "Nagpur, Maharashtra")
    y -= 13; c.drawString(left, y, f"{L['gstin']} {inv['buyer_gstin']}")
    my = H - 100
    c.setFont("Helvetica", 9)
    meta = [(L["inv"], inv["invoice_number"]), (L["date"], inv["invoice_date"].strftime(L["datefmt"]))]
    if inv["payment_terms"]:
        meta.append((L["terms"], inv["payment_terms"]))
    for lab, val in meta:
        my -= 14
        c.setFont("Helvetica-Bold", 9); c.drawString(right - 250, my, lab)
        c.setFont("Helvetica", 9); c.drawString(right - 110, my, val)
    y -= 30
    cols = [left, left + 28, left + 220, left + 275, left + 320, left + 400]
    heads = ["Sr", "Description", "HSN", "Qty", "Rate", "Amount"]
    c.setFillColor(accent); c.rect(left, y - 4, right - left, 16, fill=1, stroke=0)
    c.setFillColor(HexColor("#ffffff")); c.setFont("Helvetica-Bold", 9)
    for x, h in zip(cols, heads):
        c.drawString(x + 3, y, h)
    c.setFillColor(black); c.setFont("Helvetica", 9)
    for n, it in enumerate(inv["line_items"], 1):
        y -= 17
        vals = [str(n), it["description"], it["hsn_code"], str(it["quantity"]), inr(it["unit_price"]), inr(it["amount"])]
        for x, v in zip(cols, vals):
            c.drawString(x + 3, y, v)
        if lay_key in ("L1", "L4"):
            c.setStrokeColor(HexColor("#bbbbbb")); c.line(left, y - 4, right, y - 4)
    y -= 28
    tx = right - 200
    rows = [(L["sub"], inv["subtotal"])]
    if inv["intra"]:
        r = inv["rate"] // 2 if inv["rate"] % 2 == 0 else inv["rate"] / 2
        rows += [(L["cgst"].format(r=r), inv["cgst"]), (L["sgst"].format(r=r), inv["sgst"])]
    else:
        rows += [(L["igst"].format(r=inv["rate"]), inv["igst"])]
    for lab, val in rows:
        c.setFont("Helvetica", 9); c.drawString(tx, y, lab); c.drawRightString(right, y, inr(val)); y -= 15
    c.setFont("Helvetica-Bold", 11); c.line(tx, y + 11, right, y + 11)
    c.drawString(tx, y, L["total"]); c.drawRightString(right, y, inr(inv["total"]))
    c.setFont("Helvetica", 8)
    y -= 50; c.drawString(left, y, f"Bank: {rng.choice(['HDFC Bank', 'ICICI Bank', 'SBI'])}   A/c No: {rng.randint(10**10, 10**11)}   IFSC: {rng.choice(['HDFC0001234', 'ICIC0004321', 'SBIN0001122'])}")
    y -= 12; c.drawString(left, y, "Subject to local jurisdiction. This is a computer generated invoice.")
    c.showPage(); c.save()
    return buf.getvalue()


def rasterize(pdf_bytes, dpi) -> Image.Image:
    page = pymupdf.open(stream=pdf_bytes, filetype="pdf")[0]
    pix = page.get_pixmap(dpi=dpi)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def degrade(img: Image.Image, level: str, rng) -> Image.Image:
    if level == "clean":
        return img
    heavy = level == "heavy"
    img = img.rotate(rng.uniform(-3, 3) if heavy else rng.uniform(-1, 1), expand=True, fillcolor=(235, 235, 232), resample=Image.BICUBIC)
    if heavy:
        w, h = img.size
        img = img.resize((int(w * 0.6), int(h * 0.6)), Image.BILINEAR)
    img = img.filter(ImageFilter.GaussianBlur(1.1 if heavy else 0.5))
    img = ImageEnhance.Contrast(img).enhance(0.82 if heavy else 0.95)
    img = ImageEnhance.Brightness(img).enhance(rng.uniform(0.82, 1.05))
    arr = np.asarray(img).astype(np.float32)
    h, w = arr.shape[:2]
    if heavy:  # uneven lighting, like a phone photo
        grad = np.linspace(rng.uniform(0.75, 1.0), rng.uniform(0.9, 1.05), w)[None, :, None]
        arr = arr * grad
    arr += np.random.default_rng(rng.randint(0, 10**6)).normal(0, 14 if heavy else 6, arr.shape)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="benchmark_dataset")
    ap.add_argument("--count", type=int, default=100)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    plan = ([("digital_pdf", "clean")] * 40 + [("scan_pdf", "mild")] * 10 + [("scan_pdf", "heavy")] * 10 +
            [("png", "clean")] * 8 + [("png", "mild")] * 7 + [("jpeg_photo", "mild")] * 10 + [("jpeg_photo", "heavy")] * 15)
    plan = (plan * (a.count // len(plan) + 1))[:a.count]
    rng.shuffle(plan)
    used, truth = set(), {}
    for i, (medium, level) in enumerate(plan, 1):
        inv = make_invoice(rng, used, i)
        lay = f"L{(i - 1) % 4 + 1}"
        pdf = draw_pdf(inv, lay, rng)
        stem = f"inv_{i:03d}_{lay}_{medium}_{level}"
        if medium == "digital_pdf":
            fname = stem + ".pdf"; (out / fname).write_bytes(pdf)
        elif medium == "scan_pdf":
            fname = stem + ".pdf"; degrade(rasterize(pdf, 150), level, rng).save(out / fname, "PDF", resolution=150)
        elif medium == "png":
            fname = stem + ".png"; degrade(rasterize(pdf, 140), level, rng).convert("L").save(out / fname, "PNG", optimize=True)
        else:
            fname = stem + ".jpg"; degrade(rasterize(pdf, 160), level, rng).save(out / fname, "JPEG", quality=rng.randint(50, 72))
        truth[fname] = dict(layout=lay, medium=medium, degradation=level, tax_type="intra" if inv["intra"] else "inter",
                            supplier_name=inv["supplier_name"], supplier_gstin=inv["supplier_gstin"], invoice_number=inv["invoice_number"],
                            invoice_date=inv["invoice_date"].isoformat(), payment_terms=inv["payment_terms"],
                            payment_terms_days=inv["payment_terms_days"],
                            subtotal=str(inv["subtotal"]), cgst=str(inv["cgst"]), sgst=str(inv["sgst"]), igst=str(inv["igst"]), total=str(inv["total"]),
                            line_items=[{**it, "unit_price": str(it["unit_price"]), "amount": str(it["amount"])} for it in inv["line_items"]])
    (out / "ground_truth.json").write_text(json.dumps(truth, indent=1))
    print(f"Wrote {len(truth)} invoices + ground_truth.json to {out}/")


if __name__ == "__main__":
    main()
