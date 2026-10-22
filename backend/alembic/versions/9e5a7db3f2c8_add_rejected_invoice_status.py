"""add REJECTED to invoices.status enum

Revision ID: 9e5a7db3f2c8
Revises: 8d4f6ca2e1b7
Create Date: 2026-10-10 10:00:00.000000

Hand-written. SQLAlchemy stores enum NAMES (uppercase) for this column. REJECTED is
appended at the end of the list, which MySQL applies as a metadata-only change.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "9e5a7db3f2c8"
down_revision: Union[str, None] = "8d4f6ca2e1b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD = (
    "UPLOADED",
    "PROCESSING",
    "EXTRACTED",
    "NEEDS_REVIEW",
    "REVIEWED",
    "APPROVED",
    "EXPORTED",
)
NEW = OLD + ("REJECTED",)


def upgrade() -> None:
    op.alter_column(
        "invoices",
        "status",
        existing_type=sa.Enum(*OLD, name="invoicestatus"),
        type_=sa.Enum(*NEW, name="invoicestatus"),
        existing_nullable=False,
    )


def downgrade() -> None:
    # Fails loudly if any row is still REJECTED (move/delete those first).
    op.alter_column(
        "invoices",
        "status",
        existing_type=sa.Enum(*NEW, name="invoicestatus"),
        type_=sa.Enum(*OLD, name="invoicestatus"),
        existing_nullable=False,
    )
