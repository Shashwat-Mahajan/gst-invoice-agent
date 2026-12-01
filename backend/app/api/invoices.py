import csv
import io
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, status
from fastapi.responses import StreamingResponse

from app.api.limits import UPLOADS, too_many_requests
from app.api.schemas import InvoiceUploadResponse, InvoiceDetail, InvoiceFieldCorrection
from app.core.auth import get_current_tenant, require_role
from app.core.audit import write_audit_log, diff_fields
from app.core.db import get_db
from app.core.storage import upload_file
from app.core.tenancy import TenantContext, scoped_query
from app.models.invoice import Invoice, InvoiceStatus
from app.models.invoice_correction import InvoiceCorrection
from app.services.corrections import build_corrections
from app.services.tasks import extract_invoice_fields
from app.services.upload_validation import (
    MAX_UPLOAD_BYTES,
    check_upload,
    safe_filename,
)
from app.services.validation import (
    validate_gstin_checksum,
    validate_totals_reconciliation,
)

router = APIRouter(prefix="/invoices", tags=["invoices"])

# Statuses in which a human may correct fields. Everything else is refused:
# uploaded/processing would be wiped by the pipeline, rejected is discarded,
# exported has already left the system.
CORRECTABLE_STATUSES = (
    InvoiceStatus.EXTRACTED,
    InvoiceStatus.NEEDS_REVIEW,
    InvoiceStatus.REVIEWED,
    InvoiceStatus.APPROVED,
)


@router.post(
    "/upload", response_model=InvoiceUploadResponse, status_code=status.HTTP_201_CREATED
)
def upload_invoice(
    file: UploadFile = File(...),
    tenant: TenantContext = Depends(get_current_tenant),
    db=Depends(get_db),
):
    # Rate limit per user (see api/limits.py); every attempt counts.
    wait = UPLOADS.allow(str(tenant.user_id))
    if wait:
        raise too_many_requests(wait)

    # Read at most one byte past the limit, so an oversized upload is refused
    # without loading all of it into memory. The file's own first bytes decide
    # its type (the browser's Content-Type header is only a claim), and the
    # detected type is what gets stored.
    file_bytes = file.file.read(MAX_UPLOAD_BYTES + 1)
    check = check_upload(file_bytes)
    if check.status_code is not None:
        raise HTTPException(status_code=check.status_code, detail=check.detail)

    filename = safe_filename(file.filename)
    invoice_id = str(uuid.uuid4())
    object_name = f"{tenant.organization_id}/invoices/{invoice_id}/{filename}"

    upload_file(
        object_name=object_name, data=file_bytes, content_type=check.content_type
    )

    invoice = Invoice(
        id=invoice_id,
        organization_id=tenant.organization_id,
        storage_object_name=object_name,
        original_filename=filename,
        content_type=check.content_type,
        status=InvoiceStatus.UPLOADED,
    )
    db.add(invoice)
    db.commit()

    extract_invoice_fields.delay(invoice_id)

    return InvoiceUploadResponse(
        id=invoice_id,
        original_filename=filename,
        status=InvoiceStatus.UPLOADED.value,
        message="Uploaded. Extraction started in the background.",
    )


@router.get("/{invoice_id}", response_model=InvoiceDetail)
def get_invoice(
    invoice_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    db=Depends(get_db),
):
    invoice = scoped_query(db, Invoice, tenant).filter(Invoice.id == invoice_id).first()
    if invoice is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found"
        )
    return invoice


@router.get("", response_model=list[InvoiceDetail])
def list_invoices(
    duplicate_status: str | None = Query(
        None,
        description=(
            "Comma-separated filter on duplicate_status, e.g. "
            "'exact,near' to see only flagged duplicates, or 'none' to "
            "exclude them. Omit for no filtering (all statuses included, "
            "same as before this parameter existed)."
        ),
    ),
    status_filter: str | None = Query(
        None,
        alias="status",
        description="Comma-separated statuses, e.g. 'needs_review,extracted'. Omit for all.",
    ),
    limit: int | None = Query(None, ge=1, le=500),
    offset: int = Query(0, ge=0),
    tenant: TenantContext = Depends(get_current_tenant),
    db=Depends(get_db),
):
    query = scoped_query(db, Invoice, tenant)
    if status_filter:
        requested = [s.strip() for s in status_filter.split(",") if s.strip()]
        valid = {s.value for s in InvoiceStatus}
        invalid = [s for s in requested if s not in valid]
        if invalid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status value(s): {invalid}. Valid: {sorted(valid)}.",
            )
        query = query.filter(Invoice.status.in_([InvoiceStatus(s) for s in requested]))
    if duplicate_status:
        requested = [s.strip() for s in duplicate_status.split(",") if s.strip()]
        valid = {"not_checked", "none", "exact", "near"}
        invalid = [s for s in requested if s not in valid]
        if invalid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid duplicate_status value(s): {invalid}. "
                f"Valid values: {sorted(valid)}.",
            )
        query = query.filter(Invoice.duplicate_status.in_(requested))
    # Ordering and paging apply to every call, with or without the filters above.
    query = query.order_by(Invoice.created_at.desc()).offset(offset)
    if limit:
        query = query.limit(limit)
    return query.all()


@router.patch("/{invoice_id}", response_model=InvoiceDetail)
def correct_invoice_fields(
    invoice_id: str,
    correction: InvoiceFieldCorrection,
    tenant: TenantContext = Depends(require_role("owner", "accountant")),
    db=Depends(get_db),
):
    """Apply human field corrections. Restricted to owner/accountant --
    staff/viewer role cannot correct fields, same gate as /approve.

    Only fields explicitly sent by the client are touched (exclude_unset),
    so omitting a field leaves it as-is rather than nulling it.

    Allowed only in CORRECTABLE_STATUSES; any other status is a 409.
    Status transition: EXTRACTED or NEEDS_REVIEW -> REVIEWED. An APPROVED
    invoice can still be corrected and keeps its status.

    Every field that really changed is also stored as an InvoiceCorrection
    row in the same transaction (the data behind the correction-rate
    metrics). A no-op patch writes nothing.
    """
    invoice = scoped_query(db, Invoice, tenant).filter(Invoice.id == invoice_id).first()
    if invoice is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found"
        )

    if invoice.status not in CORRECTABLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot correct an invoice in status '{invoice.status.value}'.",
        )

    incoming = correction.model_dump(exclude_unset=True)
    if not incoming:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided to correct.",
        )

    # line_items arrives as list[LineItem]; the column stores plain JSON,
    # so normalize to dicts before diffing/assigning.
    if "line_items" in incoming and incoming["line_items"] is not None:
        incoming["line_items"] = [
            item if isinstance(item, dict) else item.model_dump()
            for item in incoming["line_items"]
        ]

    before, after = diff_fields(invoice, incoming)
    if not before:
        # Client sent identical values -- no-op, no noise audit row.
        return invoice

    # Capture the reviewer's corrections NOW, before the derived fields
    # (checksum flags, status) are added to before/after below.
    correction_rows = build_corrections(before, after)
    status_before_edit = invoice.status.value

    for field, value in after.items():
        setattr(invoice, field, value)

    # Re-run validation against the now-corrected values. Without this,
    # gstin_checksum_valid / totals_reconciled would keep displaying the
    # PRE-correction result (e.g. still "invalid" after the typo is fixed),
    # which defeats the point of showing those flags at all.
    new_gstin_valid = validate_gstin_checksum(invoice.supplier_gstin)
    new_totals_valid = validate_totals_reconciliation(
        subtotal=invoice.subtotal_amount,
        cgst=invoice.cgst_amount,
        sgst=invoice.sgst_amount,
        igst=invoice.igst_amount,
        total=invoice.total_amount,
    )
    if new_gstin_valid != invoice.gstin_checksum_valid:
        before["gstin_checksum_valid"] = invoice.gstin_checksum_valid
        after["gstin_checksum_valid"] = new_gstin_valid
        invoice.gstin_checksum_valid = new_gstin_valid
    if new_totals_valid != invoice.totals_reconciled:
        before["totals_reconciled"] = invoice.totals_reconciled
        after["totals_reconciled"] = new_totals_valid
        invoice.totals_reconciled = new_totals_valid

    if invoice.status in (InvoiceStatus.EXTRACTED, InvoiceStatus.NEEDS_REVIEW):
        before["status"] = invoice.status.value
        invoice.status = InvoiceStatus.REVIEWED
        after["status"] = InvoiceStatus.REVIEWED.value

    write_audit_log(
        db,
        organization_id=tenant.organization_id,
        actor_user_id=tenant.user_id,
        action="invoice.fields_corrected",
        entity_type="invoice",
        entity_id=invoice.id,
        before_state=before,
        after_state=after,
    )

    for row in correction_rows:
        db.add(
            InvoiceCorrection(
                organization_id=tenant.organization_id,
                invoice_id=invoice.id,
                field=row["field"],
                old_value=row["old_value"],
                new_value=row["new_value"],
                actor_user_id=str(tenant.user_id),
                invoice_status_before=status_before_edit,
            )
        )

    db.commit()
    db.refresh(invoice)
    return invoice


@router.post("/{invoice_id}/approve", response_model=InvoiceDetail)
def approve_invoice(
    invoice_id: str,
    tenant: TenantContext = Depends(require_role("owner", "accountant")),
    db=Depends(get_db),
):
    """Restricted to owner/accountant, the roles that can sign off.

    Allowed from REVIEWED (went through correction), EXTRACTED (clean
    extraction) or NEEDS_REVIEW (a human looked at a flagged invoice and
    confirmed the extraction was right, so no correction was needed).
    Any other state is rejected with 409 rather than silently allowing a
    double-approve.

    Known-invalid GSTIN checksum or totals still block approval from every
    one of those states.
    """
    invoice = scoped_query(db, Invoice, tenant).filter(Invoice.id == invoice_id).first()
    if invoice is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found"
        )

    if invoice.status not in (
        InvoiceStatus.REVIEWED,
        InvoiceStatus.EXTRACTED,
        InvoiceStatus.NEEDS_REVIEW,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot approve invoice in status '{invoice.status.value}'. "
            f"Expected 'reviewed', 'extracted' or 'needs_review'.",
        )

    # Block approval on a KNOWN failure, but allow "not_checked" through --
    # that means the field wasn't extracted at all (e.g. no GSTIN on the
    # invoice), which is different from being wrong, and shouldn't make
    # the invoice permanently unapprovable.
    validation_failures = []
    if invoice.gstin_checksum_valid == "invalid":
        validation_failures.append("GSTIN checksum is invalid")
    if invoice.totals_reconciled == "invalid":
        validation_failures.append("totals do not reconcile")
    if validation_failures:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot approve: "
            + "; ".join(validation_failures)
            + ". Correct the field(s) via PATCH first.",
        )

    status_before = invoice.status.value
    invoice.status = InvoiceStatus.APPROVED

    write_audit_log(
        db,
        organization_id=tenant.organization_id,
        actor_user_id=tenant.user_id,
        action="invoice.approved",
        entity_type="invoice",
        entity_id=invoice.id,
        before_state={"status": status_before},
        after_state={"status": InvoiceStatus.APPROVED.value},
    )

    db.commit()
    db.refresh(invoice)
    return invoice


EXPORT_CSV_COLUMNS = [
    "id",
    "invoice_number",
    "supplier_name",
    "supplier_gstin",
    "invoice_date",
    "subtotal_amount",
    "cgst_amount",
    "sgst_amount",
    "igst_amount",
    "total_amount",
    "payment_terms",
]


@router.post("/export")
def export_invoices(
    tenant: TenantContext = Depends(require_role("owner", "accountant")),
    db=Depends(get_db),
):
    """
    Exports every APPROVED invoice in the org as CSV and transitions each
    one to EXPORTED. Deliberately scoped to APPROVED only -- exporting
    anything still in NEEDS_REVIEW/EXTRACTED/REVIEWED would mean sending
    unreviewed or uncorrected data out of the system, which conflicts
    with the brief's human-review-before-action constraint. This is also
    the only path that ever moves an invoice into EXPORTED, the last
    previously-unreachable status in the enum.

    This is a mutating action (changes status, writes audit rows), not a
    read -- POST, not GET, same reasoning as /approve. Role-gated the
    same way for the same reason: exporting data outward is an
    accountant/owner-level action, not something any org member should
    trigger.

    Tally-format (XML) export is not implemented yet -- CSV only, per
    the developer's explicit "CSV first" decision. The column set above
    is a first pass at what's needed for bookkeeping import; revisit
    once there's a real downstream tool to match columns against.

    If there is nothing to export (no APPROVED invoices), returns an
    empty CSV (header row only) rather than a 404 -- "nothing to export"
    is a normal, non-error outcome here.
    """
    invoices = (
        scoped_query(db, Invoice, tenant)
        .filter(Invoice.status == InvoiceStatus.APPROVED)
        .order_by(Invoice.created_at.asc())
        .all()
    )

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=EXPORT_CSV_COLUMNS)
    writer.writeheader()

    for invoice in invoices:
        writer.writerow(
            {
                "id": invoice.id,
                "invoice_number": invoice.invoice_number or "",
                "supplier_name": invoice.supplier_name or "",
                "supplier_gstin": invoice.supplier_gstin or "",
                "invoice_date": (
                    invoice.invoice_date.isoformat() if invoice.invoice_date else ""
                ),
                "subtotal_amount": (
                    invoice.subtotal_amount
                    if invoice.subtotal_amount is not None
                    else ""
                ),
                "cgst_amount": (
                    invoice.cgst_amount if invoice.cgst_amount is not None else ""
                ),
                "sgst_amount": (
                    invoice.sgst_amount if invoice.sgst_amount is not None else ""
                ),
                "igst_amount": (
                    invoice.igst_amount if invoice.igst_amount is not None else ""
                ),
                "total_amount": (
                    invoice.total_amount if invoice.total_amount is not None else ""
                ),
                "payment_terms": invoice.payment_terms or "",
            }
        )

        status_before = invoice.status.value
        invoice.status = InvoiceStatus.EXPORTED
        write_audit_log(
            db,
            organization_id=tenant.organization_id,
            actor_user_id=tenant.user_id,
            action="invoice.exported",
            entity_type="invoice",
            entity_id=invoice.id,
            before_state={"status": status_before},
            after_state={"status": InvoiceStatus.EXPORTED.value},
        )

    db.commit()

    buffer.seek(0)
    filename = f"invoice_export_{tenant.organization_id}.csv"
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
