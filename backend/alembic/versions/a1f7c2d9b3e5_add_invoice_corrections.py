"""add invoice_corrections

Revision ID: a1f7c2d9b3e5
Revises: 9e5a7db3f2c8
Create Date: 2026-11-10
"""

from alembic import op
import sqlalchemy as sa

revision = "a1f7c2d9b3e5"
down_revision = "9e5a7db3f2c8"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "invoice_corrections",
        sa.Column("id", sa.CHAR(36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.CHAR(36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("invoice_id", sa.CHAR(36), nullable=False),
        sa.Column("field", sa.String(64), nullable=False),
        sa.Column("old_value", sa.JSON(), nullable=True),
        sa.Column("new_value", sa.JSON(), nullable=True),
        sa.Column("actor_user_id", sa.CHAR(36), nullable=False),
        sa.Column("invoice_status_before", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index(
        "ix_invoice_corrections_organization_id",
        "invoice_corrections",
        ["organization_id"],
    )
    op.create_index(
        "ix_invoice_corrections_invoice_id",
        "invoice_corrections",
        ["invoice_id"],
    )


def downgrade():
    op.drop_index("ix_invoice_corrections_invoice_id", table_name="invoice_corrections")
    op.drop_index(
        "ix_invoice_corrections_organization_id", table_name="invoice_corrections"
    )
    op.drop_table("invoice_corrections")
