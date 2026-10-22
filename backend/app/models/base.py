import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, CHAR
from sqlalchemy.orm import declared_attr

from app.core.db import Base


class UUIDPKMixin:
    # MySQL has no native UUID type -- store as CHAR(36), generate in Python
    id = Column(CHAR(36), primary_key=True, default=lambda: str(uuid.uuid4()))


class TimestampMixin:
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )


class OrgScopedMixin:
    """
    Every business-data table (invoices, POs, bank rows, exceptions, etc.)
    MUST inherit this. It is the tenant-isolation boundary -- every query
    against an org-scoped table has to filter on organization_id, enforced
    at the service layer (see app/core/tenancy.py, added in Phase 1).

    Retrofitting this onto tables after data exists is the expensive
    mistake this mixin exists to avoid.
    """

    @declared_attr
    def organization_id(cls):
        return Column(
            CHAR(36),
            ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        )
