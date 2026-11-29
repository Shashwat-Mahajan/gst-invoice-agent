"""
GET /invoices/{invoice_id}/file -- the original uploaded document, for the review screen.

Same access rules as the other invoice routes: only owners and accountants, and only invoices of the
caller's own organization (scoped_query), so another tenant's id answers 404, never the file.
The browser cannot send an Authorization header from <img>/<iframe>, so the UI fetches this route with
fetch() and shows the result through a blob URL.

Which types are shown inline, and the header-safe filename, live in services/file_serving.py
(pure functions with unit tests): only PDF, PNG and JPEG are rendered inline; anything else is
forced to download as an opaque blob, so an uploaded HTML or SVG file can never run in the app's origin.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.core.auth import require_role
from app.core.db import get_db
from app.core.storage import download_file
from app.core.tenancy import TenantContext, scoped_query
from app.models.invoice import Invoice
from app.services.file_serving import serve_headers

logger = logging.getLogger(__name__)

file_router = APIRouter(prefix="/invoices", tags=["invoices"])


@file_router.get("/{invoice_id}/file")
def get_invoice_file(
    invoice_id: str,
    tenant: TenantContext = Depends(require_role("owner", "accountant")),
    db=Depends(get_db),
):
    inv = scoped_query(db, Invoice, tenant).filter(Invoice.id == invoice_id).first()
    if inv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="invoice not found")
    try:
        data = download_file(inv.storage_object_name)
    except Exception:
        logger.exception("could not read stored file for invoice %s", invoice_id)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, detail="document storage unavailable"
        )
    media, headers = serve_headers(inv.content_type, inv.original_filename)
    return Response(content=data, media_type=media, headers=headers)
