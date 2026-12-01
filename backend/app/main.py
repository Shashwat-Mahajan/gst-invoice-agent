import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.auth import router as auth_router
from app.api.invoices import router as invoices_router
from app.api.bank import bank_router, recon_router
from app.api.payables import payables_router
from app.api.audit_log import audit_router
from app.api.exceptions import exceptions_router
from app.api.reminders import reminders_router
from app.api.invoice_rejection import rejection_router
from app.api.invoice_reprocess import reprocess_router
from app.api.invoice_file import file_router
from app.api.metrics import router as metrics_router
from app.api.invoice_counts import counts_router

app = FastAPI(title="GST Invoice & Cash-Flow Ops Agent", version="0.1.0")

app.include_router(auth_router)
app.include_router(counts_router)
app.include_router(invoices_router)
app.include_router(bank_router)
app.include_router(recon_router)
app.include_router(payables_router)
app.include_router(audit_router)
app.include_router(exceptions_router)
app.include_router(reminders_router)
app.include_router(rejection_router)
app.include_router(reprocess_router)
app.include_router(file_router)
app.include_router(metrics_router)


@app.get("/health")
def health():
    return {"status": "ok"}


# The review desk: a static HTML/JS page served by the API itself (same origin, no CORS, no build step).
# Mounted only when frontend/index.html exists, so the API still starts without it.
FRONTEND_DIR = Path(os.environ.get("FRONTEND_DIR", "/frontend"))
if (FRONTEND_DIR / "index.html").is_file():
    app.mount("/ui", StaticFiles(directory=FRONTEND_DIR, html=True), name="ui")


# Phase 1 mounted: /auth (register, login), /invoices (upload, get, list)
# Phase 3 will mount: /exceptions, /duplicates
# Phase 4 will mount: /reconciliation, /bank-transactions
# Phase 5 will mount: /approvals, /audit
