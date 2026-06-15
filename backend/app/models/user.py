"""User model — sales and manager accounts."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Integer, DateTime, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
import enum

from app.core.database import Base


class UserRole(str, enum.Enum):
    SALES = "sales"
    MANAGER = "manager"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    role: Mapped[UserRole] = mapped_column(
        SAEnum(UserRole, name="user_role", create_constraint=True), nullable=False
    )
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    quota_limit: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    is_approved: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    # Relationships
    leads = relationship("Lead", back_populates="owner", lazy="dynamic")
    follow_ups = relationship("FollowUp", back_populates="sales", lazy="dynamic")
    notifications = relationship("Notification", back_populates="user", lazy="dynamic")

    def __repr__(self) -> str:
        return f"<User {self.name} ({self.role.value})>"
