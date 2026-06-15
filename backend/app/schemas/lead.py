"""Lead-related Pydantic schemas with phone masking."""
from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field, field_validator
from uuid import UUID
from typing import Union
import uuid

from app.core.security import mask_phone


class LeadOut(BaseModel):
    """Lead response — phone is ALWAYS masked."""
    id: Union[UUID, str]  
    parent_name: str
    phone: str  # Masked via validator
    child_grade: str
    source: str
    intention_level: str
    status: str
    owner_id: Optional[Union[UUID, str]] = None
    owner_name: Optional[str] = None
    last_followup_at: Optional[datetime] = None
    entered_pool_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    @field_validator("phone", mode="before")
    @classmethod
    def ensure_masked(cls, v: str) -> str:
        return mask_phone(v)

    class Config:
        from_attributes = True


class LeadPoolFilter(BaseModel):
    """Filters for the pool list."""
    source: Optional[str] = None
    child_grade: Optional[str] = None
    intention_level: Optional[str] = None


class LeadMineFilter(BaseModel):
    """Filters for 'my leads' list."""
    status: Optional[str] = None


class ClaimResult(BaseModel):
    """Result of a claim operation."""
    success: bool
    lead: Optional[LeadOut] = None
    message: str


class FollowUpRequest(BaseModel):
    """Request body for submitting a follow-up record."""
    method: str = Field(..., pattern="^(电话|微信|到店)$")  # type: ignore[assignment]
    content: str = Field(..., min_length=1, max_length=5000)
    next_followup_at: Optional[datetime] = None
    new_status: Optional[str] = Field(
        default=None,
        pattern="^(FOLLOWING|WON|LOST)$",  # type: ignore[assignment]
    )


class FollowUpOut(BaseModel):
    """Follow-up record response."""
    id: Union[UUID, str]  
    lead_id: Union[UUID, str]
    sales_id: Union[UUID, str]
    method: str
    content: str
    next_followup_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


class StatsOverview(BaseModel):
    """Manager dashboard statistics."""
    total_leads: int
    pool_leads: int
    sales_stats: list["SalesStats"]
    status_distribution: dict
    today_claims: int
    today_followups: int


class SalesStats(BaseModel):
    sales_id: Union[UUID, str]
    sales_name: str
    lead_count: int
    new_count: int
    following_count: int
    won_count: int
    lost_count: int
    today_claims: int
    today_followups: int
