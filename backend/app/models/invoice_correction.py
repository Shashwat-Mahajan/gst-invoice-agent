from datetime import datetime

from sqlalchemy import Column, String, JSON, DateTime, CHAR

from app.core.db import Base
from app.models.base import UUIDPKMixin, OrgScopedMixin


class InvoiceCorrection(Base, UUIDPKMixin, OrgScopedMixin):
    """One row per field a reviewer changed on an invoice.

    Append-only evidence of where the pipeline was wrong. invoice_id and
    actor_user_id are deliberately not foreign keys, same pattern as
    AuditLog.entity_id: this is a record of what happened, and it must
    survive even if the referenced row ever changes.

    old_value / new_value are JSON so one column holds text, amounts
    (as strings), dates (ISO strings) and whole line-item lists.
    """

    __tablename__ = "invoice_corrections"

    invoice_id = Column(CHAR(36), nullable=False, index=True)
    field = Column(String(64), nullable=False)
    old_value = Column(JSON, nullable=True)
    new_value = Column(JSON, nullable=True)
    actor_user_id = Column(CHAR(36), nullable=False)
    # status the invoice had when the edit was made (needs_review, extracted...)
    invoice_status_before = Column(String(20), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
