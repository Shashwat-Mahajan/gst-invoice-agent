from sqlalchemy import (
    Column,
    String,
    Date,
    DateTime,
    Boolean,
    Text,
    CHAR,
    UniqueConstraint,
)

from app.core.db import Base
from app.models.base import UUIDPKMixin, TimestampMixin, OrgScopedMixin


class ReminderDraft(Base, UUIDPKMixin, TimestampMixin, OrgScopedMixin):
    """A reminder the system drafted for a human to approve. Nothing is ever sent
    automatically; "approved" only records sign-off (sending is a later integration)."""

    __tablename__ = "reminder_drafts"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "invoice_id", "kind", name="uq_reminder_org_invoice_kind"
        ),
    )

    invoice_id = Column(
        CHAR(36), nullable=False, index=True
    )  # informational pointer, not a real FK
    kind = Column(String(20), nullable=False)  # overdue | due_soon
    subject = Column(String(255), nullable=False)
    body = Column(Text, nullable=False)
    due_date = Column(Date, nullable=True)
    due_assumed = Column(Boolean, nullable=False, default=False)
    status = Column(
        String(20), nullable=False, default="draft", index=True
    )  # draft | approved | dismissed
    decided_by = Column(CHAR(36), nullable=True)
    decided_at = Column(DateTime, nullable=True)
