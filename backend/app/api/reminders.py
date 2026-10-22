from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.ops_schemas import ReminderGenerateResponse, ReminderOut
from app.core.audit import write_audit_log
from app.core.auth import get_current_tenant, require_role
from app.core.db import get_db
from app.core.tenancy import TenantContext, scoped_query
from app.models.reminder_draft import ReminderDraft
from app.services.payables import get_unpaid
from app.services.reminder_text import build_reminder

reminders_router = APIRouter(prefix="/reminders", tags=["reminders"])
VALID_STATUSES = {"draft", "approved", "dismissed"}


@reminders_router.post("/generate", response_model=ReminderGenerateResponse)
def generate_reminders(
    tenant: TenantContext = Depends(require_role("owner", "accountant")),
    db=Depends(get_db),
):
    """Draft payment reminders for unpaid invoices that are overdue or due within 7 days.
    One draft per invoice per kind: re-running never duplicates, and a dismissed draft
    is not recreated. Drafts only; nothing is sent."""
    items = [u for u in get_unpaid(db, tenant) if u.bucket in ("overdue", "due_soon")]
    existing = {
        (r.invoice_id, r.kind) for r in scoped_query(db, ReminderDraft, tenant).all()
    }
    created = skipped = 0
    for u in items:
        if (u.invoice.id, u.bucket) in existing:
            skipped += 1
            continue
        inv = u.invoice
        subject, body = build_reminder(
            u.bucket,
            inv.supplier_name,
            inv.invoice_number,
            inv.invoice_date,
            inv.total_amount,
            u.due_date,
            u.due_assumed,
            u.days_overdue,
        )
        draft = ReminderDraft(
            organization_id=tenant.organization_id,
            invoice_id=inv.id,
            kind=u.bucket,
            subject=subject[:255],
            body=body,
            due_date=u.due_date,
            due_assumed=u.due_assumed,
            status="draft",
        )
        db.add(draft)
        db.flush()
        write_audit_log(
            db,
            organization_id=tenant.organization_id,
            actor_user_id=tenant.user_id,
            action="reminder.draft_generated",
            entity_type="reminder",
            entity_id=draft.id,
            after_state={"invoice_id": inv.id, "kind": u.bucket, "status": "draft"},
        )
        created += 1
    db.commit()
    return ReminderGenerateResponse(
        created=created,
        skipped_existing=skipped,
        overdue_invoices=sum(1 for u in items if u.bucket == "overdue"),
        due_soon_invoices=sum(1 for u in items if u.bucket == "due_soon"),
    )


@reminders_router.get("", response_model=list[ReminderOut])
def list_reminders(
    status_: str | None = Query(
        None, alias="status", description="Comma-separated: draft,approved,dismissed"
    ),
    tenant: TenantContext = Depends(get_current_tenant),
    db=Depends(get_db),
):
    q = scoped_query(db, ReminderDraft, tenant)
    if status_:
        req = [s.strip() for s in status_.split(",") if s.strip()]
        if bad := [s for s in req if s not in VALID_STATUSES]:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, f"Invalid status value(s): {bad}."
            )
        q = q.filter(ReminderDraft.status.in_(req))
    return q.order_by(ReminderDraft.created_at.desc()).all()


def _decide(
    db, tenant, reminder_id: str, new_status: str, action: str
) -> ReminderDraft:
    r = (
        scoped_query(db, ReminderDraft, tenant)
        .filter(ReminderDraft.id == reminder_id)
        .first()
    )
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Reminder not found")
    if r.status != "draft":
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Reminder is already '{r.status}'."
        )
    before = r.status
    r.status = new_status
    r.decided_by = tenant.user_id
    r.decided_at = datetime.utcnow()
    write_audit_log(
        db,
        organization_id=tenant.organization_id,
        actor_user_id=tenant.user_id,
        action=action,
        entity_type="reminder",
        entity_id=r.id,
        before_state={"status": before},
        after_state={"status": new_status},
    )
    db.commit()
    db.refresh(r)
    return r


@reminders_router.post("/{reminder_id}/approve", response_model=ReminderOut)
def approve_reminder(
    reminder_id: str,
    tenant: TenantContext = Depends(require_role("owner", "accountant")),
    db=Depends(get_db),
):
    """Records sign-off only. No email/SMS is sent by this system yet."""
    return _decide(db, tenant, reminder_id, "approved", "reminder.approved")


@reminders_router.post("/{reminder_id}/dismiss", response_model=ReminderOut)
def dismiss_reminder(
    reminder_id: str,
    tenant: TenantContext = Depends(require_role("owner", "accountant")),
    db=Depends(get_db),
):
    return _decide(db, tenant, reminder_id, "dismissed", "reminder.dismissed")
