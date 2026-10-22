from sqlalchemy import (
    Column,
    String,
    Numeric,
    Date,
    DateTime,
    JSON,
    CHAR,
    UniqueConstraint,
)

from app.core.db import Base
from app.models.base import UUIDPKMixin, TimestampMixin, OrgScopedMixin


class BankTransaction(Base, UUIDPKMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "bank_transactions"
    __table_args__ = (
        # Re-uploading an overlapping statement must not create duplicate rows.
        UniqueConstraint("organization_id", "txn_hash", name="uq_bank_txn_org_hash"),
    )

    # -- from the statement --
    txn_date = Column(Date, nullable=False, index=True)
    narration = Column(String(1000), nullable=False, default="")
    reference = Column(String(100), nullable=True)
    debit = Column(Numeric(14, 2), nullable=False, default=0)  # money out
    credit = Column(Numeric(14, 2), nullable=False, default=0)  # money in
    balance = Column(Numeric(14, 2), nullable=True)
    source_filename = Column(String(255), nullable=True)
    upload_batch_id = Column(CHAR(36), nullable=False, index=True)
    txn_hash = Column(String(64), nullable=False)

    # -- reconciliation --
    # "unmatched" / "suggested" (system proposal, needs human) / "confirmed" (human signed off)
    match_status = Column(String(20), nullable=False, default="unmatched", index=True)
    # informational pointer, deliberately not a real FK (same pattern as duplicate_of_invoice_id)
    matched_invoice_id = Column(CHAR(36), nullable=True, index=True)
    match_score = Column(Numeric(4, 2), nullable=True)
    match_kind = Column(String(20), nullable=True)  # exact / tds_adjusted / manual
    match_reasons = Column(JSON, nullable=True)
    # invoice ids a human rejected for this txn -- never re-suggested
    rejected_invoice_ids = Column(JSON, nullable=True)
    confirmed_by = Column(CHAR(36), nullable=True)
    confirmed_at = Column(DateTime, nullable=True)
