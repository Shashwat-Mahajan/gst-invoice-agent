from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, Query

from app.api.ops_schemas import AuditLogOut
from app.core.auth import require_role
from app.core.db import get_db
from app.core.tenancy import TenantContext, scoped_query
from app.models.audit import AuditLog

audit_router = APIRouter(prefix="/audit", tags=["audit"])


@audit_router.get("", response_model=list[AuditLogOut])
def list_audit_log(
    entity_type: str | None = Query(
        None, description="e.g. invoice, bank_transaction, bank_statement, reminder"
    ),
    entity_id: str | None = None,
    action: str | None = Query(None, description="Exact action, e.g. invoice.approved"),
    actor_user_id: str | None = None,
    date_from: date | None = Query(None, description="Inclusive, UTC date"),
    date_to: date | None = Query(None, description="Inclusive, UTC date"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    tenant: TenantContext = Depends(require_role("owner", "accountant")),
    db=Depends(get_db),
):
    """Read-only, newest first. No write/update/delete path exists for audit rows."""
    q = scoped_query(db, AuditLog, tenant)
    if entity_type:
        q = q.filter(AuditLog.entity_type == entity_type)
    if entity_id:
        q = q.filter(AuditLog.entity_id == entity_id)
    if action:
        q = q.filter(AuditLog.action == action)
    if actor_user_id:
        q = q.filter(AuditLog.actor_user_id == actor_user_id)
    if date_from:
        q = q.filter(AuditLog.created_at >= datetime.combine(date_from, time.min))
    if date_to:
        q = q.filter(
            AuditLog.created_at
            < datetime.combine(date_to + timedelta(days=1), time.min)
        )
    return q.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit).all()
