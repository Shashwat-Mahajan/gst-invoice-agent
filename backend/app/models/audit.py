from sqlalchemy import Column, String, ForeignKey, CHAR, JSON

from app.core.db import Base
from app.models.base import UUIDPKMixin, TimestampMixin, OrgScopedMixin


class AuditLog(Base, UUIDPKMixin, TimestampMixin, OrgScopedMixin):
    """
    Append-only. No update/delete path is ever exposed for this table --
    not even to OWNER role. If a record is wrong, a correcting entry is
    added; nothing is ever mutated or removed.
    """

    __tablename__ = "audit_logs"

    actor_user_id = Column(CHAR(36), ForeignKey("users.id"), nullable=True)
    action = Column(String(255), nullable=False)          # e.g. "invoice.approved"
    entity_type = Column(String(100), nullable=False)     # e.g. "invoice", "exception"
    entity_id = Column(CHAR(36), nullable=False)
    before_state = Column(JSON, nullable=True)
    after_state = Column(JSON, nullable=True)
    note = Column(String(1000), nullable=True)
