#!/usr/bin/env python3
"""
Synthetic STRESS set for the GST invoice pipeline (20 invoices).

Purpose: find wording / layout bugs that the four templates of generate_invoices.py can never
expose, because the same person wrote the templates and the regexes. This is NOT a benchmark of
real-world accuracy and must never be mixed into the seed-7 / seed-11 numbers. Report it as a
"synthetic stress set" and treat it as development data: fix what generalizes, do not quote it as
held-out.

What varies (each invoice uses a different mix):
  - label wording: "Sold By", "Billing Address", "Customer Details", "Invoice To", "Document No.",
    "Voucher No.", "Inv #", "Invoice Value", "Net Payable", "Taxable Amt", "Central GST", ...
  - the buyer block printed BEFORE the supplier block (S2)
  - buyer GSTIN shown / not shown, ship-to block repeated
  - label column drawn before the value column (how many real PDFs extract)
  - date formats: 05/06/2026, 05-Jun-2026, 5th Jun 2026, 05.06.26, June 5, 2026, 2026/06/05, ...
    (some deliberately ambiguous day/month, printed day-first as Indian invoices do)
  - amounts: lakh-style commas, western commas, no commas, "Rs." prefix
  - 80 mm thermal-receipt style bills (with a time after the date)
  - rotated / blurred / noisy PNG and JPEG images, and image-only (scan) PDFs

Output folder layout and ground_truth.json keys match generate_invoices.py, so
run_benchmark.py accepts it unchanged:

    python benchmark/generate_stress_set.py --out benchmark/benchmark_dataset_stress --seed 21
"""

import argparse
import json
import random
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
from reportlab.pdfgen import canvas

CENT = Decimal("0.01")
GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
PAN_LETTERS = "ABCDEFGHJKLMNPRSTUVWXYZ"
MONTHS_SHORT = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
]
MONTHS_LONG = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def q(x) -> Decimal:
    return Decimal(x).quantize(CENT, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------- GSTIN
def gstin_check_char(first14: str) -> str:
    """Standard GSTIN checksum character for the first 14 characters."""
    total = 0
    for i, ch in enumerate(first14):
        prod = GSTIN_CHARS.index(ch) * (2 if i % 2 else 1)
        total += prod // 36 + prod % 36
    return GSTIN_CHARS[(36 - total % 36) % 36]


assert gstin_check_char("27AAPFU0939F1Z") == "V"  # known-valid example: 27AAPFU0939F1ZV


def make_gstin(rng: random.Random, state_code: str) -> str:
    pan = (
        "".join(rng.choice(PAN_LETTERS) for _ in range(5))
        + "".join(rng.choice("0123456789") for _ in range(4))
        + rng.choice(PAN_LETTERS)
    )
    base = state_code + pan + "1Z"
    return base + gstin_check_char(base)


# ---------------------------------------------------------------- formatting
def group_indian(int_str: str) -> str:
    if len(int_str) <= 3:
        return int_str
    head, tail = int_str[:-3], int_str[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts + [tail])


def fmt_money(v, mode: str, prefix: bool = False) -> str:
    ip, fp = f"{q(v):.2f}".split(".")
    if mode in ("indian", "rs_prefix"):
        s = f"{group_indian(ip)}.{fp}"
    elif mode == "western":
        s = f"{int(ip):,}.{fp}"
    else:  # plain
        s = f"{ip}.{fp}"
    if prefix and mode == "rs_prefix":
        s = "Rs. " + s
    return s


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suf = "th"
    else:
        suf = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


def fmt_date(d: date, kind: str) -> str:
    ms, ml = MONTHS_SHORT[d.month - 1], MONTHS_LONG[d.month - 1]
    return {
        "dmy_slash": f"{d.day:02d}/{d.month:02d}/{d.year}",
        "dmy_mon": f"{d.day:02d}-{ms}-{d.year}",
        "dmy_mon2": f"{d.day:02d}-{ms}-{d.year % 100:02d}",
        "ordinal": f"{ordinal(d.day)} {ms} {d.year}",
        "dmy_dot2": f"{d.day:02d}.{d.month:02d}.{d.year % 100:02d}",
        "mdy_long": f"{ml} {d.day}, {d.year}",
        "ymd_slash": f"{d.year}/{d.month:02d}/{d.day:02d}",
        "long": f"{d.day} {ml} {d.year}",
        "iso": d.isoformat(),
    }[kind]


# ---------------------------------------------------------------- data pools
SUPPLIER_STEMS = [
    "Sri Lakshmi",
    "Bharat",
    "Orange City",
    "Vidarbha",
    "Annapurna",
    "Shree Ganesh",
    "Raj",
    "Maharashtra",
    "Deccan",
    "Krishna",
    "Sai Samarth",
    "Godavari",
    "Ambika",
    "Jai Hind",
    "Triveni",
    "Saraswati",
    "Hanuman",
    "Gajanan",
]
SUPPLIER_KINDS = [
    "Traders",
    "Enterprises",
    "Agencies",
    "Industries",
    "Suppliers",
    "Distributors",
    "Electricals",
    "Hardware",
]
SUFFIXES = ["", " & Co.", " Pvt Ltd", " LLP", " Pvt. Ltd."]
BUYERS = [
    "Kesari Retail Pvt Ltd",
    "Meenakshi Stores",
    "Patil Mart LLP",
    "Bhosale Foods Pvt Ltd",
    "Dange Brothers",
    "Orion Supermart Pvt Ltd",
]
CITIES = [  # (city, state, GST state code)
    ("Nagpur", "Maharashtra", "27"),
    ("Pune", "Maharashtra", "27"),
    ("Mumbai", "Maharashtra", "27"),
    ("Hyderabad", "Telangana", "36"),
    ("Bengaluru", "Karnataka", "29"),
    ("Ahmedabad", "Gujarat", "24"),
    ("Lucknow", "Uttar Pradesh", "09"),
    ("Delhi", "Delhi", "07"),
    ("Kolkata", "West Bengal", "19"),
    ("Chennai", "Tamil Nadu", "33"),
]
STREETS = [
    "Station Road",
    "Industrial Estate",
    "MG Road",
    "Market Yard",
    "Civil Lines",
    "Ring Road",
]
ITEMS = [  # (description, HSN, low price, high price)
    ("Ball Bearing 6305", "8482", 150, 900),
    ("A4 Paper Ream", "4802", 220, 450),
    ("LED Tube 20W", "9405", 180, 520),
    ("Copper Cable 4 sqmm (per roll)", "8544", 1800, 6200),
    ("Safety Gloves", "4015", 60, 240),
    ("Hand Sanitizer 500ml", "3808", 90, 260),
    ("Packing Tape 72mm", "3919", 45, 130),
    ("Steel Almirah", "9403", 6500, 19000),
    ("Printer Ink Bottle", "3215", 280, 950),
    ("Wall Clock", "9105", 220, 1400),
    ("Water Can 20L", "3924", 110, 340),
    ("Cement Bag 50kg", "2523", 330, 460),
]
TERMS = [
    ("Net 30", 30),
    ("Net 60", 60),
    ("Net 15 days", 15),
    ("Due on receipt", 0),
    ("30 days from invoice date", 30),
    ("Payable within 45 days", 45),
]
BANKS = [
    ("SBI", "SBIN"),
    ("HDFC Bank", "HDFC"),
    ("ICICI Bank", "ICIC"),
    ("Axis Bank", "UTIB"),
]
INV_PATTERNS = [
    lambda r: f"INV/26-27/{r.randint(1, 999):04d}",
    lambda r: f"2026-27/{r.randint(1, 999)}",
    lambda r: f"T-{r.randint(1000, 9999)}",
    lambda r: f"SI/{r.randint(1000, 9999)}",
    lambda r: f"{r.randint(100000, 999999)}",
    lambda r: f"KT/26/{r.randint(1000, 2999)}",
    lambda r: f"B{r.randint(1, 99):02d}/{r.randint(100, 999)}",
]


def make_invoice(
    rng: random.Random, tax_type: str, n_items: int, ambiguous_date: bool
) -> dict:
    s_city, s_state, s_code = rng.choice(CITIES)
    if tax_type == "intra":
        same = [c for c in CITIES if c[1] == s_state]
        b_city, b_state, b_code = rng.choice(same)
    else:
        other = [c for c in CITIES if c[1] != s_state]
        b_city, b_state, b_code = rng.choice(other)

    name = (
        rng.choice(SUPPLIER_STEMS)
        + " "
        + rng.choice(SUPPLIER_KINDS)
        + rng.choice(SUFFIXES)
    )
    stem = name.split()[0].lower()

    if ambiguous_date:  # day <= 12 and day != month: dd/mm vs mm/dd really is ambiguous
        month = rng.randint(4, 10)
        day = rng.choice([d for d in range(1, 13) if d != month])
        inv_date = date(2026, month, day)
    else:
        inv_date = date(2026, 4, 1) + timedelta(days=rng.randint(0, 197))

    items = []
    for desc, hsn, lo, hi in rng.sample(ITEMS, n_items):
        qty = rng.randint(1, 40)
        price = q(Decimal(str(round(rng.uniform(lo, hi), 2))))
        items.append(
            {
                "description": desc,
                "hsn_code": hsn,
                "quantity": qty,
                "unit_price": price,
                "amount": q(price * qty),
            }
        )
    subtotal = sum((it["amount"] for it in items), Decimal("0.00"))
    rate = rng.choice([5, 12, 18])
    if tax_type == "intra":
        cgst = sgst = q(subtotal * Decimal(rate) / Decimal(200))
        igst = q(Decimal(0))
    else:
        cgst = sgst = q(Decimal(0))
        igst = q(subtotal * Decimal(rate) / Decimal(100))
    total = subtotal + cgst + sgst + igst
    terms, terms_days = rng.choice(TERMS)
    bank, ifsc_prefix = rng.choice(BANKS)

    return {
        "tax_type": tax_type,
        "rate": rate,
        "supplier_name": name,
        "supplier_gstin": make_gstin(rng, s_code),
        "supplier_addr": f"{rng.randint(1, 450)}, {rng.choice(STREETS)}, {s_city}, {s_state}",
        "supplier_phone": "9" + "".join(rng.choice("0123456789") for _ in range(9)),
        "supplier_email": f"accounts@{stem}.in",
        "buyer_name": rng.choice(BUYERS),
        "buyer_gstin": make_gstin(rng, b_code),
        "buyer_addr": f"{rng.randint(1, 450)}, {rng.choice(STREETS)}, {b_city}, {b_state}",
        "invoice_number": rng.choice(INV_PATTERNS)(rng),
        "invoice_date": inv_date,
        "time": f"{rng.randint(9, 21):02d}:{rng.randint(0, 59):02d}",
        "payment_terms": terms,
        "terms_days": terms_days,
        "items": items,
        "subtotal": subtotal,
        "cgst": cgst,
        "sgst": sgst,
        "igst": igst,
        "total": total,
        "bank": bank,
        "acct": "".join(rng.choice("0123456789") for _ in range(12)),
        "ifsc": f"{ifsc_prefix}0{rng.randint(100000, 999999)}",
    }


# ---------------------------------------------------------------- layout -> drawing ops
DEFAULT_STYLE = dict(
    supplier_heading=None,
    buyer_heading="Bill To",
    buyer_first=False,
    buyer_gstin=True,
    ship_to=False,
    gstin_label="GSTIN",
    inv_label="Invoice No.",
    date_label="Invoice Date",
    terms_label="Payment Terms",
    date_fmt="dmy_slash",
    sub_label="Sub Total",
    tax_style="short",
    total_label="Grand Total",
    money="indian",
    two_col=False,
    labels_first=False,
    bank=True,
    title="TAX INVOICE",
    ambiguous_date=False,
)


def tax_label(st: dict, inv: dict, kind: str) -> str:
    r = inv["rate"]
    half = r / 2
    if st["tax_style"] == "short":
        return {
            "cgst": f"CGST @{half:g}%",
            "sgst": f"SGST @{half:g}%",
            "igst": f"IGST @{r:g}%",
        }[kind]
    if st["tax_style"] == "long":
        return {
            "cgst": f"Central GST ({half:g}%)",
            "sgst": f"State GST ({half:g}%)",
            "igst": f"Integrated GST ({r:g}%)",
        }[kind]
    return {"cgst": "Output CGST", "sgst": "Output SGST", "igst": "Output IGST"}[kind]


def build_a4(inv: dict, st: dict):
    W, M = 595.0, 36.0
    ops = []

    def T(x, y, size, text, bold=False, align="l"):
        ops.append(("text", x, y, size, text, bold, align))

    def L(x1, y1, x2, y2, w=0.6):
        ops.append(("line", x1, y1, x2, y2, w))

    def supplier_block(y, heading):
        if heading:
            T(M, y, 9, heading, True)
            y += 14
        T(M, y, 15, inv["supplier_name"], True)
        y += 17
        T(M, y, 9.5, inv["supplier_addr"])
        y += 13
        T(M, y, 9.5, f"{st['gstin_label']} {inv['supplier_gstin']}")
        y += 13
        T(M, y, 9.5, f"Ph: {inv['supplier_phone']}   Email: {inv['supplier_email']}")
        return y + 22

    def buyer_block(y, heading):
        T(M, y, 9, heading if heading.endswith(":") else heading + ":", True)
        y += 13
        T(M, y, 10.5, inv["buyer_name"], True)
        y += 14
        T(M, y, 9.5, inv["buyer_addr"])
        y += 13
        if st["buyer_gstin"]:
            T(M, y, 9.5, f"{st['gstin_label']} {inv['buyer_gstin']}")
            y += 13
        return y + 8

    meta = [
        (st["inv_label"], inv["invoice_number"]),
        (st["date_label"], fmt_date(inv["invoice_date"], st["date_fmt"])),
        (st["terms_label"], inv["payment_terms"]),
    ]

    def draw_meta(x, y, value_dx):
        rows = [(lab, val, y + 16 * k) for k, (lab, val) in enumerate(meta)]
        if st["labels_first"]:  # whole label column, then whole value column
            for lab, _, ry in rows:
                T(x, ry, 9.5, lab, True)
            for _, val, ry in rows:
                T(x + value_dx, ry, 9.5, val)
        else:
            for lab, val, ry in rows:
                T(x, ry, 9.5, lab, True)
                T(x + value_dx, ry, 9.5, val)
        return y + 16 * len(rows) + 8

    y = 56.0
    if st["buyer_first"]:
        T(W / 2, y, 13, st["title"], True, "c")
        y += 26
        y = buyer_block(y, st["buyer_heading"])
        if st["ship_to"]:
            y = buyer_block(y, "Ship To")
        y = supplier_block(y, "From:")
        y = draw_meta(M, y, 120)
    else:
        y = supplier_block(y, st["supplier_heading"])
        T(W / 2, y, 13, st["title"], True, "c")
        y += 22
        y0 = y
        y = buyer_block(y, st["buyer_heading"])
        if st["ship_to"]:
            y = buyer_block(y, "Ship To")
        if st["two_col"]:
            y = max(y, draw_meta(335, y0, 105))
        else:
            y = draw_meta(M, y, 120)

    cols = {
        "sr": M + 4,
        "desc": M + 28,
        "hsn": 330,
        "qty": 392,
        "rate": 468,
        "amt": W - M - 4,
    }
    y += 4
    L(M, y - 12, W - M, y - 12)
    T(cols["sr"], y, 9, "Sr", True)
    T(cols["desc"], y, 9, "Description", True)
    T(cols["hsn"], y, 9, "HSN", True)
    T(cols["qty"], y, 9, "Qty", True, "r")
    T(cols["rate"], y, 9, "Rate", True, "r")
    T(cols["amt"], y, 9, "Amount", True, "r")
    y += 6
    L(M, y, W - M, y)
    y += 14
    for n, it in enumerate(inv["items"], 1):
        T(cols["sr"], y, 9.5, str(n))
        T(cols["desc"], y, 9.5, it["description"])
        T(cols["hsn"], y, 9.5, it["hsn_code"])
        T(cols["qty"], y, 9.5, str(it["quantity"]), align="r")
        T(cols["rate"], y, 9.5, fmt_money(it["unit_price"], st["money"]), align="r")
        T(cols["amt"], y, 9.5, fmt_money(it["amount"], st["money"]), align="r")
        y += 17
    L(M, y - 5, W - M, y - 5)
    y += 12

    rows = [(st["sub_label"], inv["subtotal"], False)]
    if inv["tax_type"] == "intra":
        rows += [
            (tax_label(st, inv, "cgst"), inv["cgst"], False),
            (tax_label(st, inv, "sgst"), inv["sgst"], False),
        ]
    else:
        rows.append((tax_label(st, inv, "igst"), inv["igst"], False))
    rows.append((st["total_label"], inv["total"], True))
    for lab, amt, bold in rows:
        if bold:
            L(335, y - 12, W - M, y - 12)
        T(335, y, 10, lab, bold)
        T(W - M - 4, y, 10, fmt_money(amt, st["money"], prefix=True), bold, "r")
        y += 16

    y += 16
    if st["bank"]:
        T(
            M,
            y,
            8.5,
            f"Bank: {inv['bank']}   A/c No: {inv['acct']}   IFSC: {inv['ifsc']}",
        )
        y += 14
    T(M, y, 8, "E. & O.E.  Goods once sold will not be taken back.")
    T(W - M, y + 30, 9, f"For {inv['supplier_name']}", True, "r")
    T(W - M, y + 60, 8.5, "Authorised Signatory", False, "r")
    return ops, W, max(842.0, y + 90)


def build_receipt(inv: dict, st: dict):
    W, M = 226.0, 10.0  # 80 mm thermal roll
    ops = []

    def T(x, y, size, text, bold=False, align="l"):
        ops.append(("text", x, y, size, text, bold, align))

    def L(y):
        ops.append(("line", M, y, W - M, y, 0.5))

    def C(y, size, text, bold=False):
        T(W / 2, y, size, text, bold, "c")

    y = 22.0
    C(y, 11, inv["supplier_name"], True)
    y += 13
    C(y, 7.5, inv["supplier_addr"])
    y += 10
    C(y, 8, f"{st['gstin_label']} {inv['supplier_gstin']}")
    y += 10
    C(y, 8, f"Ph: {inv['supplier_phone']}")
    y += 12
    C(y, 9, st["title"], True)
    y += 6
    L(y)
    y += 11
    T(M, y, 8, f"{st['inv_label']}: {inv['invoice_number']}")
    y += 10
    T(
        M,
        y,
        8,
        f"{st['date_label']}: {fmt_date(inv['invoice_date'], st['date_fmt'])} {inv['time']}",
    )
    y += 10
    T(M, y, 8, f"{st['terms_label']}: {inv['payment_terms']}")
    y += 10
    T(M, y, 8, f"Customer: {inv['buyer_name']}")
    y += 10
    if st["buyer_gstin"]:
        T(M, y, 8, f"Cust GSTIN: {inv['buyer_gstin']}")
        y += 10
    y += 2
    L(y)
    y += 11
    for it in inv["items"]:
        T(M, y, 8, it["description"])
        y += 10
        T(M, y, 8, f"{it['quantity']} x {fmt_money(it['unit_price'], st['money'])}")
        T(W - M, y, 8, fmt_money(it["amount"], st["money"]), align="r")
        y += 11
    L(y - 3)
    y += 9

    rows = [(st["sub_label"], inv["subtotal"], False)]
    if inv["tax_type"] == "intra":
        rows += [
            (tax_label(st, inv, "cgst"), inv["cgst"], False),
            (tax_label(st, inv, "sgst"), inv["sgst"], False),
        ]
    else:
        rows.append((tax_label(st, inv, "igst"), inv["igst"], False))
    rows.append((st["total_label"], inv["total"], True))
    for lab, amt, bold in rows:
        T(M, y, 9 if bold else 8, lab, bold)
        T(
            W - M,
            y,
            9 if bold else 8,
            fmt_money(amt, st["money"], prefix=True),
            bold,
            "r",
        )
        y += 12
    y += 6
    C(y, 8, "Thank you. Visit again.")
    return ops, W, y + 24


# ---------------------------------------------------------------- renderers
_font_cache: dict = {}


def get_font(size: int, bold: bool):
    key = (size, bold)
    if key not in _font_cache:
        names = (
            ["arialbd.ttf", "DejaVuSans-Bold.ttf"]
            if bold
            else ["arial.ttf", "DejaVuSans.ttf"]
        )
        font = None
        for n in names:
            try:
                font = ImageFont.truetype(n, size)
                break
            except OSError:
                continue
        if font is None:
            try:
                font = ImageFont.load_default(size=size)
            except TypeError:
                font = ImageFont.load_default()
        _font_cache[key] = font
    return _font_cache[key]


def render_pdf(ops, W, H, path: Path):
    c = canvas.Canvas(str(path), pagesize=(W, H))
    for op in ops:
        if op[0] == "text":
            _, x, y, size, text, bold, align = op
            c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
            if align == "l":
                c.drawString(x, H - y, text)
            elif align == "r":
                c.drawRightString(x, H - y, text)
            else:
                c.drawCentredString(x, H - y, text)
        else:
            _, x1, y1, x2, y2, w = op
            c.setLineWidth(w)
            c.line(x1, H - y1, x2, H - y2)
    c.showPage()
    c.save()


def render_image(ops, W, H, scale: float) -> Image.Image:
    img = Image.new("RGB", (int(W * scale), int(H * scale)), "white")
    d = ImageDraw.Draw(img)
    for op in ops:
        if op[0] == "text":
            _, x, y, size, text, bold, align = op
            font = get_font(max(8, int(round(size * scale))), bold)
            anchor = {"l": "ls", "r": "rs", "c": "ms"}[align]
            d.text(
                (x * scale, y * scale),
                text,
                font=font,
                fill=(20, 20, 20),
                anchor=anchor,
            )
        else:
            _, x1, y1, x2, y2, w = op
            d.line(
                [(x1 * scale, y1 * scale), (x2 * scale, y2 * scale)],
                fill=(60, 60, 60),
                width=max(1, int(round(w * scale))),
            )
    return img


def degrade(img: Image.Image, rng: random.Random, nprng) -> Image.Image:
    img = img.rotate(
        rng.uniform(-1.8, 1.8),
        resample=Image.BICUBIC,
        expand=True,
        fillcolor=(255, 255, 255),
    )
    img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.5, 0.9)))
    img = ImageEnhance.Contrast(img).enhance(rng.uniform(0.9, 1.05))
    img = ImageEnhance.Brightness(img).enhance(rng.uniform(0.93, 1.03))
    arr = np.asarray(img).astype(np.float32)
    arr += nprng.normal(0, 3.5, arr.shape)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


# ---------------------------------------------------------------- the 20 invoices
# (layout, builder, medium, degradation, tax_type, n_items, style overrides)
SPECS = [
    # A: label wording
    (
        "S1",
        "a4",
        "digital_pdf",
        "clean",
        "intra",
        3,
        dict(
            supplier_heading="Sold By",
            buyer_heading="Billing Address",
            buyer_gstin=False,
            gstin_label="GST Registration No:",
            inv_label="Invoice Number :",
            date_label="Invoice Date :",
            sub_label="Taxable Amt",
            tax_style="long",
            total_label="Invoice Value",
            money="rs_prefix",
            ambiguous_date=True,
        ),
    ),
    (
        "S2",
        "a4",
        "digital_pdf",
        "clean",
        "inter",
        2,
        dict(buyer_first=True, date_fmt="dmy_mon"),
    ),
    (
        "S3",
        "a4",
        "digital_pdf",
        "clean",
        "intra",
        4,
        dict(
            buyer_heading="Customer Details",
            inv_label="Document No.",
            date_label="Date",
            total_label="Net Payable",
            money="western",
        ),
    ),
    (
        "S4",
        "a4",
        "digital_pdf",
        "clean",
        "inter",
        3,
        dict(
            inv_label="Voucher No.",
            date_label="Dated",
            sub_label="Net Amount",
            tax_style="output",
            total_label="Amount Payable",
            labels_first=True,
            date_fmt="dmy_mon2",
        ),
    ),
    (
        "S5",
        "a4",
        "digital_pdf",
        "clean",
        "intra",
        3,
        dict(
            inv_label="Tax Invoice No:",
            date_label="Bill Date",
            sub_label="Amount before tax",
            tax_style="long",
            total_label="Total Invoice Value",
            money="plain",
        ),
    ),
    (
        "S6",
        "a4",
        "digital_pdf",
        "clean",
        "intra",
        2,
        dict(
            inv_label="Inv #",
            date_label="Inv. Dt.",
            gstin_label="GST No.",
            ship_to=True,
            total_label="Total Amount",
            two_col=True,
        ),
    ),
    (
        "S7",
        "a4",
        "digital_pdf",
        "clean",
        "inter",
        3,
        dict(
            buyer_heading="Invoice To",
            buyer_gstin=False,
            tax_style="long",
            date_fmt="long",
        ),
    ),
    (
        "S8",
        "a4",
        "digital_pdf",
        "clean",
        "intra",
        4,
        dict(
            supplier_heading="Seller",
            buyer_heading="Buyer",
            date_fmt="dmy_dot2",
            sub_label="Taxable Value",
            money="western",
        ),
    ),
    # B: awkward date formats on otherwise standard labels
    ("S9", "a4", "digital_pdf", "clean", "intra", 3, dict(date_fmt="ordinal")),
    (
        "S10",
        "a4",
        "digital_pdf",
        "clean",
        "inter",
        2,
        dict(date_fmt="dmy_dot2", ambiguous_date=True),
    ),
    ("S11", "a4", "digital_pdf", "clean", "intra", 3, dict(date_fmt="mdy_long")),
    ("S12", "a4", "digital_pdf", "clean", "inter", 3, dict(date_fmt="ymd_slash")),
    # C: thermal receipts (80 mm), date followed by a time
    (
        "S13",
        "receipt",
        "digital_pdf",
        "clean",
        "intra",
        3,
        dict(
            inv_label="Bill No",
            date_label="Date",
            total_label="TOTAL",
            terms_label="Payment",
            buyer_gstin=False,
            ambiguous_date=True,
        ),
    ),
    (
        "S14",
        "receipt",
        "digital_pdf",
        "clean",
        "inter",
        2,
        dict(
            inv_label="Inv No",
            date_label="Dt",
            sub_label="Net Amt",
            total_label="Grand Total",
            terms_label="Terms",
            buyer_gstin=False,
            date_fmt="dmy_mon2",
            money="plain",
        ),
    ),
    (
        "S15",
        "receipt",
        "digital_pdf",
        "clean",
        "intra",
        3,
        dict(
            inv_label="Bill No.",
            date_label="Date",
            total_label="Amount Payable",
            terms_label="Payment Terms",
            buyer_gstin=True,
            date_fmt="dmy_slash",
        ),
    ),
    # D: images (rotated, blurred, noisy) and image-only scan PDFs
    ("S16", "a4", "png", "mild", "intra", 3, dict(two_col=True)),
    (
        "S17",
        "a4",
        "jpeg_photo",
        "mild",
        "inter",
        3,
        dict(
            inv_label="Bill No.",
            date_label="Bill Date",
            total_label="Grand Total",
            money="western",
            date_fmt="dmy_mon",
        ),
    ),
    (
        "S18",
        "a4",
        "jpeg_photo",
        "mild",
        "intra",
        2,
        dict(
            supplier_heading="Sold By",
            buyer_heading="Billing Address",
            buyer_gstin=False,
            total_label="Invoice Value",
            sub_label="Taxable Amt",
            tax_style="long",
            money="rs_prefix",
        ),
    ),
    (
        "S19",
        "a4",
        "scan_pdf",
        "mild",
        "intra",
        3,
        dict(
            buyer_heading="Customer Details",
            inv_label="Document No.",
            date_fmt="ordinal",
        ),
    ),
    ("S20", "receipt", "scan_pdf", "mild", "intra", 3, dict(buyer_gstin=False)),
]
EXT = {"digital_pdf": "pdf", "scan_pdf": "pdf", "png": "png", "jpeg_photo": "jpg"}


def truth_entry(layout, medium, degr, inv) -> dict:
    return {
        "layout": layout,
        "medium": medium,
        "degradation": degr,
        "tax_type": inv["tax_type"],
        "supplier_name": inv["supplier_name"],
        "supplier_gstin": inv["supplier_gstin"],
        "invoice_number": inv["invoice_number"],
        "invoice_date": inv["invoice_date"].isoformat(),
        "payment_terms": inv["payment_terms"],
        "payment_terms_days": inv["terms_days"],
        "subtotal": str(inv["subtotal"]),
        "cgst": str(inv["cgst"]),
        "sgst": str(inv["sgst"]),
        "igst": str(inv["igst"]),
        "total": str(inv["total"]),
        "line_items": [
            {
                "description": it["description"],
                "hsn_code": it["hsn_code"],
                "quantity": it["quantity"],
                "unit_price": str(it["unit_price"]),
                "amount": str(it["amount"]),
            }
            for it in inv["items"]
        ],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="benchmark/benchmark_dataset_stress")
    ap.add_argument("--seed", type=int, default=21)
    a = ap.parse_args()

    rng = random.Random(a.seed)
    nprng = np.random.default_rng(a.seed)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    truth, seen = {}, set()
    for i, (layout, kind, medium, degr, tax, n_items, over) in enumerate(
        SPECS, start=1
    ):
        st = {**DEFAULT_STYLE, **over}
        inv = make_invoice(rng, tax, n_items, st["ambiguous_date"])
        key = (inv["supplier_gstin"], inv["invoice_number"])
        assert key not in seen, "duplicate supplier+number"
        seen.add(key)
        assert inv["subtotal"] + inv["cgst"] + inv["sgst"] + inv["igst"] == inv["total"]
        assert inv["supplier_gstin"] != inv["buyer_gstin"]

        ops, W, H = (build_a4 if kind == "a4" else build_receipt)(inv, st)
        name = f"inv_{i:03d}_{layout}_{medium}_{degr}.{EXT[medium]}"
        path = out / name
        if medium == "digital_pdf":
            render_pdf(ops, W, H, path)
        else:
            img = degrade(
                render_image(ops, W, H, 2.2 if kind == "a4" else 3.0), rng, nprng
            )
            if medium == "png":
                img.save(path, "PNG")
            elif medium == "jpeg_photo":
                img.save(path, "JPEG", quality=62)
            else:  # scan_pdf: an image-only PDF
                img.convert("RGB").save(path, "PDF", resolution=200.0)
        truth[name] = truth_entry(layout, medium, degr, inv)

    (out / "ground_truth.json").write_text(json.dumps(truth, indent=1))
    print(f"Wrote {len(truth)} invoices + ground_truth.json to {out}/")


if __name__ == "__main__":
    main()
