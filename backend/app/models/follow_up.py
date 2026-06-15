"""FollowUp model — records of sales follow-up activities on leads."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import String, DateTime, Enum as SAEnum, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
import enum

from app.core.database import Base


class FollowUpMethod(str, enum.Enum):
    PHONE = "电话"
    WECHAT = "微信"
    VISIT = "到店"


class FollowUp(Base):
    __tablename__ = "follow_ups"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sales_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    method: Mapped[FollowUpMethod] = mapped_column(
        SAEnum(FollowUpMethod, name="followup_method", create_constraint=True), nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    next_followup_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    # Relationships
    lead: Mapped["Lead"] = relationship("Lead", back_populates="follow_ups")
    sales: Mapped["User"] = relationship("User", back_populates="follow_ups")

    def __repr__(self) -> str:
        return f"<FollowUp {self.method.value} on lead {self.lead_id}>"
