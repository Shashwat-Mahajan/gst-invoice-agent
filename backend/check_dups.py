from app.core.db import SessionLocal
from app.models.invoice import Invoice
from app.services.duplicate_rules import is_near_duplicate

db = SessionLocal()
org = (
    db.query(Invoice.organization_id)
    .filter(Invoice.id == "d3b0977c-010f-4398-be44-cdebb73aec7b")
    .scalar()
)
rows = db.query(Invoice).filter(Invoice.organization_id == org).all()


def f(i):
    return {
        "supplier_gstin": i.supplier_gstin,
        "supplier_name": i.supplier_name,
        "invoice_number": i.invoice_number,
        "invoice_date": i.invoice_date,
        "total_amount": i.total_amount,
    }


hits = []
for n, a in enumerate(rows):
    for b in rows[n + 1 :]:
        if is_near_duplicate(f(a), f(b)):
            hits.append((a.original_filename, b.original_filename))

print(len(rows), "invoices;", len(hits), "pairs the new rule confirms as duplicates")
for h in hits:
    print(*h)
db.close()