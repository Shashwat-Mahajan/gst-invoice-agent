"""
backend/app/core/audit.py

The ONLY place that should insert AuditLog rows. Matches app/models/audit.py:
  actor_user_id, action, entity_type, entity_id, before_state, after_state, note
(organization_id / id / timestamps come from the mixins.)

Append-only: no update/delete helpers on purpose.
Does NOT commit -- the caller's session commits, so the audit row lands in the
same transaction as the change it describes.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.audit import AuditLog

logger = logging.getLogger(__name__)


def _jsonable(value: Any) -> Any:
    """JSON columns can't store Decimal/date/Enum. Convert recursively."""
    if isinstance(value, Decimal):
        return str(value)  # keep exact precision, avoid float rounding
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def write_audit_log(
    db: Session,
    *,
    organization_id: str,
    action: str,
    entity_type: str,
    entity_id: str,
    actor_user_id: Optional[str] = None,
    before_state: Optional[dict] = None,
    after_state: Optional[dict] = None,
    note: Optional[str] = None,
) -> AuditLog:
    """Stage (not commit) an AuditLog row.

    action convention: "<entity>.<verb>", e.g. "invoice.fields_corrected",
    "invoice.reviewed", "invoice.approved". actor_user_id=None means a system
    action (e.g. the Celery pipeline setting needs_review).
    """
    entry = AuditLog(
        organization_id=str(organization_id),
        actor_user_id=str(actor_user_id) if actor_user_id else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        before_state=_jsonable(before_state),
        after_state=_jsonable(after_state),
        note=note,
    )
    db.add(entry)
    logger.info(
        "audit: org=%s actor=%s %s %s/%s",
        organization_id,
        actor_user_id,
        action,
        entity_type,
        entity_id,
    )
    return entry


def diff_fields(obj: Any, new_values: dict[str, Any]) -> tuple[dict, dict]:
    """Return (before, after) containing ONLY fields whose value changed."""
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    for field, new in new_values.items():
        old = getattr(obj, field, None)
        if old != new:
            before[field] = old
            after[field] = new
    return before, after
