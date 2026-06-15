"""Lead model — the core entity representing a student enrollment lead."""
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    String, Integer, DateTime, Enum as SAEnum, ForeignKey, Text, Boolean
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
import enum

from app.core.database import Base


class LeadStatus(str, enum.Enum):
    POOL = "POOL"            # 公海
    NEW = "NEW"              # 待跟进 (just claimed)
    FOLLOWING = "FOLLOWING"  # 跟进中
    WON = "WON"              # 已成单 (terminal)
    LOST = "LOST"            # 已流失 (terminal)


class LeadSource(str, enum.Enum):
    WECHAT = "微信"
    DOUYIN = "抖音"
    REFERRAL = "转介绍"
    BAIDU = "百度"
    OFFLINE = "线下活动"
    OTHER = "其他"


class LeadIntention(str, enum.Enum):
    HIGH = "高"
    MEDIUM = "中"
    LOW = "低"


# Valid state transitions
VALID_TRANSITIONS: dict[LeadStatus, set[LeadStatus]] = {
    LeadStatus.POOL: {LeadStatus.NEW},
    LeadStatus.NEW: {LeadStatus.FOLLOWING, LeadStatus.POOL},
    LeadStatus.FOLLOWING: {LeadStatus.FOLLOWING, LeadStatus.WON, LeadStatus.LOST, LeadStatus.POOL},
    LeadStatus.WON: set(),    # Terminal
    LeadStatus.LOST: set(),   # Terminal
}


class Lead(Base):
    __tablename__ = "leads"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    parent_name: Mapped[str] = mapped_column(String(100), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    child_grade: Mapped[str] = mapped_column(String(50), nullable=False)
    source: Mapped[LeadSource] = mapped_column(
        SAEnum(LeadSource, name="lead_source", create_constraint=True), nullable=False
    )
    intention_level: Mapped[LeadIntention] = mapped_column(
        SAEnum(LeadIntention, name="lead_intention", create_constraint=True), nullable=False
    )
    status: Mapped[LeadStatus] = mapped_column(
        SAEnum(LeadStatus, name="lead_status", create_constraint=True),
        default=LeadStatus.POOL,
        nullable=False,
        index=True,
    )
    owner_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    last_followup_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    entered_pool_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)  # optimistic lock
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    owner: Mapped[Optional["User"]] = relationship("User", back_populates="leads")
    follow_ups: Mapped[list["FollowUp"]] = relationship(
        "FollowUp", back_populates="lead", lazy="dynamic", cascade="all, delete-orphan"
    )

    def can_transition_to(self, target: LeadStatus) -> bool:
        """Check if a state transition is valid."""
        return target in VALID_TRANSITIONS.get(self.status, set())

    @property
    def is_terminal(self) -> bool:
        return self.status in (LeadStatus.WON, LeadStatus.LOST)

    def __repr__(self) -> str:
        return f"<Lead {self.parent_name} [{self.status.value}]>"
