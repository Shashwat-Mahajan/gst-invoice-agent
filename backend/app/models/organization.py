from sqlalchemy import Column, String, Boolean
from sqlalchemy.orm import relationship

from app.core.db import Base
from app.models.base import UUIDPKMixin, TimestampMixin


class Organization(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "organizations"

    name = Column(String(255), nullable=False)
    gstin = Column(String(15), nullable=True)  # the org's own GSTIN, if registered
    is_active = Column(Boolean, default=True, nullable=False)

    users = relationship("User", back_populates="organization", cascade="all, delete-orphan")
