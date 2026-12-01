"""unique index on users.email

Revision ID: b3d9e2a7c4f1
Revises: a1f7c2d9b3e5
Create Date: 2026-12-01
"""

from alembic import op

revision = "b3d9e2a7c4f1"
down_revision = "a1f7c2d9b3e5"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("ux_users_email", "users", ["email"], unique=True)


def downgrade():
    op.drop_index("ux_users_email", table_name="users")
