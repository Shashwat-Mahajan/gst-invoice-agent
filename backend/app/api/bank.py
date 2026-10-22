import hashlib
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from app.api.bank_schemas import (
    BankTxnOut,
    BankUploadResponse,
    ConfirmRequest,
    InvoiceSummary,
    ReconRunResponse,
    SuggestionOut,
)
from app.core.audit import write_audit_log
from app.core.auth import get_current_tenant, require_role
from app.core.db import get_db
from app.core.tenancy import TenantContext, scoped_query
from app.models.bank_transaction import BankTransaction
from app.models.invoice import Invoice, InvoiceStatus
from app.services.bank_parser import BankTxn, parse_bank_csv
from app.services.reconciliation_matching import (
    SUGGEST_THRESHOLD,
    InvoiceLite,
    match_all,
)

bank_router = APIRouter(prefix="/bank-transactions", tags=["bank-transactions"])
recon_router = APIRouter(prefix="/reconciliation", tags=["reconciliation"])

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MATCHABLE_INVOICE_STATUSES = (InvoiceStatus.APPROVED, InvoiceStatus.EXPORTED)
VALID_MATCH_STATUSES = {"unmatched", "suggested", "confirmed"}


def _hashes(txns: list[BankTxn]) -> list[str]:
    """Stable per-row hash. Identical rows inside one file get an occurrence index
    so two genuinely identical transactions aren't collapsed, while re-uploading an
    overlapping statement still reproduces the same hashes."""
    seen: dict[str, int] = {}
    out = []
    for t in txns:
        base = f"{t.txn_date}|{t.debit}|{t.credit}|{t.narration}|{t.ref}|{t.balance}"
        occ = seen.get(base, 0)
        seen[base] = occ + 1
        out.append(hashlib.sha256(f"{base}|{occ}".encode()).hexdigest())
    return out


def _clear_match(t: BankTransaction) -> None:
    t.match_status = "unmatched"
    t.matched_invoice_id = None
    t.match_score = None
    t.match_kind = None
    t.match_reasons = None


def _get_txn(db, tenant, txn_id: str) -> BankTransaction:
    txn = (
        scoped_query(db, BankTransaction, tenant)
        .filter(BankTransaction.id == txn_id)
        .first()
    )
    if txn is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bank transaction not found")
    return txn


# ---------------------------------------------------------------- bank upload / list


@bank_router.post(
    "/upload", response_model=BankUploadResponse, status_code=status.HTTP_201_CREATED
)
def upload_bank_statement(
    file: UploadFile = File(...),
    tenant: TenantContext = Depends(require_role("owner", "accountant")),
    db=Depends(get_db),
):
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Only .csv bank statements are supported."
        )
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "File exceeds 5 MB limit."
        )

    parsed = parse_bank_csv(data)
    if not parsed.txns:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "No transactions could be parsed.",
                "warnings": parsed.warnings,
            },
        )

    hashes = _hashes(parsed.txns)
    existing: set[str] = set()
    for i in range(0, len(hashes), 500):
        chunk = hashes[i : i + 500]
        rows = (
            scoped_query(db, BankTransaction, tenant)
            .with_entities(BankTransaction.txn_hash)
            .filter(BankTransaction.txn_hash.in_(chunk))
            .all()
        )
        existing.update(h for (h,) in rows)

    batch_id = str(uuid.uuid4())
    inserted = 0
    for t, h in zip(parsed.txns, hashes):
        if h in existing:
            continue
        db.add(
            BankTransaction(
                organization_id=tenant.organization_id,
                txn_date=t.txn_date,
                narration=t.narration[:1000],
                reference=(t.ref or None),
                debit=t.debit,
                credit=t.credit,
                balance=t.balance,
                source_filename=file.filename,
                upload_batch_id=batch_id,
                txn_hash=h,
                match_status="unmatched",
            )
        )
        inserted += 1

    write_audit_log(
        db,
        organization_id=tenant.organization_id,
        actor_user_id=tenant.user_id,
        action="bank_statement.uploaded",
        entity_type="bank_statement",
        entity_id=batch_id,
        after_state={
            "filename": file.filename,
            "rows_parsed": len(parsed.txns),
            "inserted": inserted,
            "skipped_already_uploaded": len(parsed.txns) - inserted,
        },
    )
    db.commit()
    return BankUploadResponse(
        upload_batch_id=batch_id,
        rows_parsed=len(parsed.txns),
        inserted=inserted,
        skipped_already_uploaded=len(parsed.txns) - inserted,
        warnings=parsed.warnings,
    )


@bank_router.get("", response_model=list[BankTxnOut])
def list_bank_transactions(
    match_status: str | None = Query(
        None, description="Comma-separated: unmatched,suggested,confirmed"
    ),
    tenant: TenantContext = Depends(get_current_tenant),
    db=Depends(get_db),
):
    q = scoped_query(db, BankTransaction, tenant)
    if match_status:
        req = [s.strip() for s in match_status.split(",") if s.strip()]
        bad = [s for s in req if s not in VALID_MATCH_STATUSES]
        if bad:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Invalid match_status value(s): {bad}. Valid: {sorted(VALID_MATCH_STATUSES)}.",
            )
        q = q.filter(BankTransaction.match_status.in_(req))
    return q.order_by(
        BankTransaction.txn_date.desc(), BankTransaction.created_at.desc()
    ).all()


# ---------------------------------------------------------------- reconciliation


@recon_router.post("/run", response_model=ReconRunResponse)
def run_reconciliation(
    tenant: TenantContext = Depends(require_role("owner", "accountant")),
    db=Depends(get_db),
):
    """(Re)compute suggestions. Never touches confirmed matches. Previous *suggested*
    rows are reset and recomputed; pairs a human rejected are never re-suggested.
    Suggestions only -- nothing is marked paid until someone confirms."""
    confirmed_invoice_ids = {
        i
        for (i,) in scoped_query(db, BankTransaction, tenant)
        .with_entities(BankTransaction.matched_invoice_id)
        .filter(BankTransaction.match_status == "confirmed")
        .all()
    }
    invoices = [
        i
        for i in scoped_query(db, Invoice, tenant)
        .filter(
            Invoice.status.in_(MATCHABLE_INVOICE_STATUSES),
            Invoice.total_amount.isnot(None),
        )
        .all()
        if i.id not in confirmed_invoice_ids
    ]
    txns = (
        scoped_query(db, BankTransaction, tenant)
        .filter(
            BankTransaction.match_status.in_(["unmatched", "suggested"]),
            BankTransaction.debit > 0,
        )
        .order_by(BankTransaction.txn_date, BankTransaction.created_at)
        .all()
    )

    for t in txns:
        _clear_match(t)

    lite_invoices = [
        InvoiceLite(
            i.id, i.supplier_name, i.invoice_number, i.invoice_date, i.total_amount
        )
        for i in invoices
    ]
    lite_txns = [
        BankTxn(
            t.txn_date,
            t.narration,
            t.debit,
            t.credit,
            t.reference or "",
            t.balance,
            idx,
        )
        for idx, t in enumerate(txns)
    ]
    excluded = {
        (inv_id, idx)
        for idx, t in enumerate(txns)
        for inv_id in (t.rejected_invoice_ids or [])
    }

    matches = match_all(lite_invoices, lite_txns, excluded=excluded)
    for m in matches:
        t = txns[m.txn_row]
        t.match_status = "suggested"
        t.matched_invoice_id = m.invoice_id
        t.match_score = m.score
        t.match_kind = m.amount_kind
        t.match_reasons = m.reasons
    db.commit()

    return ReconRunResponse(
        transactions_considered=len(txns),
        invoices_considered=len(invoices),
        suggested=sum(1 for m in matches if m.band == "suggested"),
        possible=sum(1 for m in matches if m.band == "possible"),
    )


@recon_router.get("/suggestions", response_model=list[SuggestionOut])
def list_suggestions(
    tenant: TenantContext = Depends(get_current_tenant),
    db=Depends(get_db),
):
    txns = (
        scoped_query(db, BankTransaction, tenant)
        .filter(BankTransaction.match_status == "suggested")
        .order_by(BankTransaction.match_score.desc(), BankTransaction.txn_date)
        .all()
    )
    ids = [t.matched_invoice_id for t in txns if t.matched_invoice_id]
    invs = (
        {
            i.id: i
            for i in scoped_query(db, Invoice, tenant).filter(Invoice.id.in_(ids)).all()
        }
        if ids
        else {}
    )
    out = []
    for t in txns:
        inv = invs.get(t.matched_invoice_id)
        out.append(
            SuggestionOut(
                transaction=BankTxnOut.model_validate(t),
                invoice=(
                    InvoiceSummary(
                        id=inv.id,
                        supplier_name=inv.supplier_name,
                        invoice_number=inv.invoice_number,
                        invoice_date=inv.invoice_date,
                        total_amount=inv.total_amount,
                        status=inv.status.value,
                    )
                    if inv
                    else None
                ),
                band=(
                    "suggested"
                    if (t.match_score or 0) >= SUGGEST_THRESHOLD
                    else "possible"
                ),
            )
        )
    return out


@recon_router.post("/{txn_id}/confirm", response_model=BankTxnOut)
def confirm_match(
    txn_id: str,
    body: ConfirmRequest,
    tenant: TenantContext = Depends(require_role("owner", "accountant")),
    db=Depends(get_db),
):
    """Human sign-off. No body invoice_id = accept the suggestion; with invoice_id = manual match."""
    txn = _get_txn(db, tenant, txn_id)
    if txn.match_status == "confirmed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Transaction is already matched.")
    if txn.debit <= 0:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Only debit (payment) transactions can be matched to invoices.",
        )
    invoice_id = body.invoice_id or txn.matched_invoice_id
    if (
        body.invoice_id
        and txn.matched_invoice_id
        and body.invoice_id != txn.matched_invoice_id
        and not body.override
    ):
        suggested = (
            scoped_query(db, Invoice, tenant)
            .filter(Invoice.id == txn.matched_invoice_id)
            .first()
        )
        label = (
            f"{suggested.invoice_number} ({suggested.id})"
            if suggested
            else txn.matched_invoice_id
        )
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"This payment's suggested invoice is {label}, but you supplied a different invoice_id. "
            'To accept the suggestion, send an empty body {}. To deliberately override it, add "override": true.',
        )
    if not invoice_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "No suggestion on this transaction; provide invoice_id for a manual match.",
        )
    invoice = scoped_query(db, Invoice, tenant).filter(Invoice.id == invoice_id).first()
    if invoice is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invoice not found")
    if invoice.status not in MATCHABLE_INVOICE_STATUSES:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Invoice is '{invoice.status.value}'; only approved/exported invoices can be matched.",
        )
    taken = (
        scoped_query(db, BankTransaction, tenant)
        .filter(
            BankTransaction.matched_invoice_id == invoice_id,
            BankTransaction.match_status == "confirmed",
        )
        .first()
    )
    if taken is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Invoice is already matched to another transaction.",
        )

    before = {
        "match_status": txn.match_status,
        "matched_invoice_id": txn.matched_invoice_id,
    }
    if body.invoice_id and body.invoice_id != txn.matched_invoice_id:
        txn.match_kind, txn.match_score, txn.match_reasons = (
            "manual",
            None,
            ["manual match by user"],
        )
    txn.match_status = "confirmed"
    txn.matched_invoice_id = invoice_id
    txn.confirmed_by = tenant.user_id
    txn.confirmed_at = datetime.utcnow()

    write_audit_log(
        db,
        organization_id=tenant.organization_id,
        actor_user_id=tenant.user_id,
        action="bank_transaction.match_confirmed",
        entity_type="bank_transaction",
        entity_id=txn.id,
        before_state=before,
        after_state={
            "match_status": "confirmed",
            "matched_invoice_id": invoice_id,
            "match_kind": txn.match_kind,
        },
        note=body.note,
    )
    db.commit()
    db.refresh(txn)
    return txn


@recon_router.post("/{txn_id}/reject", response_model=BankTxnOut)
def reject_suggestion(
    txn_id: str,
    tenant: TenantContext = Depends(require_role("owner", "accountant")),
    db=Depends(get_db),
):
    """Reject a suggestion. That invoice is never re-suggested for this transaction."""
    txn = _get_txn(db, tenant, txn_id)
    if txn.match_status != "suggested":
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only suggested matches can be rejected."
        )
    rejected_invoice = txn.matched_invoice_id
    txn.rejected_invoice_ids = list(txn.rejected_invoice_ids or []) + [
        rejected_invoice
    ]  # reassign: JSON change tracking
    _clear_match(txn)
    write_audit_log(
        db,
        organization_id=tenant.organization_id,
        actor_user_id=tenant.user_id,
        action="bank_transaction.suggestion_rejected",
        entity_type="bank_transaction",
        entity_id=txn.id,
        before_state={
            "match_status": "suggested",
            "matched_invoice_id": rejected_invoice,
        },
        after_state={"match_status": "unmatched"},
    )
    db.commit()
    db.refresh(txn)
    return txn


@recon_router.post("/{txn_id}/unmatch", response_model=BankTxnOut)
def unmatch(
    txn_id: str,
    tenant: TenantContext = Depends(require_role("owner", "accountant")),
    db=Depends(get_db),
):
    """Undo a confirmed match (mistakes happen). The audit trail keeps both events."""
    txn = _get_txn(db, tenant, txn_id)
    if txn.match_status != "confirmed":
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only confirmed matches can be unmatched."
        )
    old_invoice = txn.matched_invoice_id
    txn.rejected_invoice_ids = list(txn.rejected_invoice_ids or []) + [old_invoice]
    _clear_match(txn)
    txn.confirmed_by = None
    txn.confirmed_at = None
    write_audit_log(
        db,
        organization_id=tenant.organization_id,
        actor_user_id=tenant.user_id,
        action="bank_transaction.match_removed",
        entity_type="bank_transaction",
        entity_id=txn.id,
        before_state={"match_status": "confirmed", "matched_invoice_id": old_invoice},
        after_state={"match_status": "unmatched"},
    )
    db.commit()
    db.refresh(txn)
    return txn
