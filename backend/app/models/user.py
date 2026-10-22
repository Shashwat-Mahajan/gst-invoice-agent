import enum

from sqlalchemy import Column, String, Boolean, Enum
from sqlalchemy.orm import relationship

from app.core.db import Base
from app.models.base import UUIDPKMixin, TimestampMixin, OrgScopedMixin


class UserRole(str, enum.Enum):
    OWNER = "owner"          # full org control, billing, user management
    ACCOUNTANT = "accountant"  # can approve/reject exceptions, export
    REVIEWER = "reviewer"    # can edit extractions, resolve exceptions, cannot approve export
    VIEWER = "viewer"        # read-only dashboards


class User(Base, UUIDPKMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "users"

    email = Column(String(255), nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=True)
    role = Column(Enum(UserRole), nullable=False, default=UserRole.VIEWER)
    is_active = Column(Boolean, default=True, nullable=False)

    organization = relationship("Organization", back_populates="users")

    __table_args__ = (
        # same email can exist in different orgs, but must be unique within one org
        # enforced via a composite unique constraint added in the alembic migration
    )
