"""Probe: does showing the LLM the regex's reading (the "hint") make it copy the regex's mistake?

Run INSIDE the backend container (the folder ./backend is mounted at /app):

    docker compose exec backend python scripts/probe_hint.py inv_001_L1_digital_pdf_clean.pdf bench4@example.com invoice_number

It loads the stored invoice image, then asks the LLM for ONE field a few times WITH the hint the pipeline sends and
a few times WITHOUT it. Costs roughly 2-3K Groq tokens per call (default 2 + 2 calls). Read-only: changes nothing.
"""
import os
import sys

# make `app` importable when run as `python scripts/<name>.py` (only the scripts folder is on the path then)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sys
from io import BytesIO

from app.core.db import SessionLocal
from app.core.storage import download_file
from app.models import Invoice, User
from app.services import llm_verification as L


def page_png(data: bytes, content_type: str) -> bytes:
    if content_type == "application/pdf":
        from pdf2image import convert_from_bytes
        image = convert_from_bytes(data)[0]
    else:
        from PIL import Image
        image = Image.open(BytesIO(data)).convert("RGB")
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__)
    filename, email, field = argv[0], argv[1], argv[2]
    repeats = int(argv[3]) if len(argv) > 3 else 2
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        inv = (db.query(Invoice).filter(Invoice.organization_id == user.organization_id,
                                        Invoice.original_filename == filename).first())
        if inv is None:
            sys.exit(f"{filename} not found for {email}")
        ocr = inv.raw_ocr_output or {}
        hint = ((ocr.get("extracted") or {}).get(field) or {}).get("value")
        png = page_png(download_file(inv.storage_object_name), inv.content_type)
        print(f"field={field}  regex hint={hint!r}  stored final value={getattr(inv, field, None)!r}\n")
        for label, heuristic_values in (("WITH hint ", {field: hint}), ("NO hint   ", {})):
            for i in range(repeats):
                usage: dict = {}
                result = L.verify_fields(png, [field], heuristic_values, usage_sink=usage)
                value = (result.get(field) or {}).get("value")
                print(f"{label} call {i + 1}: {value!r}   tokens={usage.get('total_tokens')}")
    finally:
        db.close()


if __name__ == "__main__":
    main(sys.argv[1:])