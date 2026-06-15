"""Lead management endpoints — pool, claim, mine, follow-up, release."""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.auth import get_current_user, require_role
from app.core.config import settings
from app.core.limiter import limiter
from app.core.exceptions import ValidationException
from app.models.user import User, UserRole
from app.schemas.lead import (
    LeadOut,
    LeadPoolFilter,
    LeadMineFilter,
    ClaimResult,
    FollowUpRequest,
    FollowUpOut,
)
from app.schemas.common import PaginationParams, PaginatedResponse
from app.services import lead_service

router = APIRouter(prefix="/api/leads", tags=["Leads"])


# ---------------------------------------------------------------------------
# Pool listing
# ---------------------------------------------------------------------------

@router.get("/pool", response_model=PaginatedResponse[LeadOut])
async def get_pool(
    request: Request,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    source: Optional[str] = Query(None),
    child_grade: Optional[str] = Query(None),
    intention_level: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List leads in the public pool with filters and pagination."""
    pagination = PaginationParams(page=page, size=size)
    filters = LeadPoolFilter(
        source=source, child_grade=child_grade, intention_level=intention_level
    )
    items, total = await lead_service.list_pool_leads(db, pagination, filters)

    # Eager-load owner names
    lead_outs = []
    for lead in items:
        lo = LeadOut.model_validate(lead).model_dump(mode="json")
        lo["owner_name"] = lead.owner.name if lead.owner else None
        lead_outs.append(LeadOut(**lo))

    pages = (total + size - 1) // size if total > 0 else 0
    return PaginatedResponse(
        items=lead_outs,
        total=total,
        page=page,
        size=size,
        pages=pages,
    )


# ---------------------------------------------------------------------------
# Claim (core concurrent operation)
# ---------------------------------------------------------------------------

@router.post("/{lead_id}/claim", response_model=ClaimResult)
@limiter.limit(settings.CLAIM_RATE_LIMIT)
async def claim_lead(
    lead_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
):
    """Claim a lead from the pool. Requires Idempotency-Key header."""
    result = await lead_service.claim_lead(db, lead_id, current_user, idempotency_key)
    return result


# ---------------------------------------------------------------------------
# My leads
# ---------------------------------------------------------------------------

@router.get("/mine", response_model=PaginatedResponse[LeadOut])
async def get_my_leads(
    request: Request,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List leads owned by the current user."""
    pagination = PaginationParams(page=page, size=size)
    filters = LeadMineFilter(status=status)
    items, total = await lead_service.list_my_leads(db, current_user, pagination, filters)

    lead_outs = []
    for lead in items:
        lo = LeadOut.model_validate(lead).model_dump(mode="json")
        lo["owner_name"] = current_user.name
        lead_outs.append(LeadOut(**lo))

    pages = (total + size - 1) // size if total > 0 else 0
    return PaginatedResponse(
        items=lead_outs,
        total=total,
        page=page,
        size=size,
        pages=pages,
    )


# ---------------------------------------------------------------------------
# Follow-up
# ---------------------------------------------------------------------------

@router.post("/{lead_id}/follow-up", response_model=dict)
@limiter.limit(settings.FOLLOWUP_RATE_LIMIT)
async def follow_up_lead(
    lead_id: uuid.UUID,
    body: FollowUpRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
):
    """Submit a follow-up record. Requires Idempotency-Key header."""
    result = await lead_service.create_follow_up(
        db=db,
        lead_id=lead_id,
        user=current_user,
        idempotency_key=idempotency_key,
        method=body.method,
        content=body.content,
        next_followup_at=body.next_followup_at,
        new_status=body.new_status,
    )
    return result


# ---------------------------------------------------------------------------
# Release back to pool
# ---------------------------------------------------------------------------

@router.post("/{lead_id}/release", response_model=dict)
async def release_lead(
    lead_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Release a lead back to the public pool."""
    result = await lead_service.release_lead(db, lead_id, current_user)
    return result


# ---------------------------------------------------------------------------
# Soft delete (manager only) — move lead to recycle bin
# ---------------------------------------------------------------------------

@router.post("/{lead_id}/delete")
async def delete_lead(
    lead_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.MANAGER)),
):
    """Soft-delete a lead (manager only). The lead goes to the recycle bin for 7 days."""
    return await lead_service.soft_delete_lead(db, lead_id, current_user)


# ---------------------------------------------------------------------------
# Recycle bin (manager only)
# ---------------------------------------------------------------------------

@router.get("/recycle-bin")
async def get_recycle_bin(
    request: Request,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.MANAGER)),
):
    """List softly-deleted leads in the recycle bin (manager only, 7-day retention)."""
    pagination = PaginationParams(page=page, size=size)
    items, total = await lead_service.list_recycle_bin(db, pagination)
    pages = (total + size - 1) // size if total > 0 else 0
    return {"items": items, "total": total, "page": page, "size": size, "pages": pages}


# ---------------------------------------------------------------------------
# Restore from recycle bin (manager only)
# ---------------------------------------------------------------------------

@router.post("/{lead_id}/restore")
async def restore_lead(
    lead_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.MANAGER)),
):
    """Restore a lead from the recycle bin (manager only)."""
    return await lead_service.restore_lead(db, lead_id, current_user)


# ---------------------------------------------------------------------------
# Sales detail (manager only) — view a salesperson's leads with follow-ups
# ---------------------------------------------------------------------------

@router.get("/sales/{sales_id}/detail")
async def get_sales_detail(
    sales_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.MANAGER)),
):
    """Get all leads and their follow-ups for a specific salesperson (manager only)."""
    return await lead_service.get_sales_leads_detail(db, sales_id)


# ---------------------------------------------------------------------------
# Suggestion (manager only) — submit a follow-up suggestion to a salesperson
# ---------------------------------------------------------------------------

@router.post("/sales/{sales_id}/suggest")
async def suggest_to_sales(
    sales_id: uuid.UUID,
    request: Request,
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.MANAGER)),
):
    """Submit a follow-up suggestion to a salesperson (manager only)."""
    suggestion = body.get("suggestion", "").strip()
    if not suggestion:
        from app.core.exceptions import ValidationException
        raise ValidationException("建议内容不能为空")
    return await lead_service.submit_suggestion(db, sales_id, current_user, suggestion)
