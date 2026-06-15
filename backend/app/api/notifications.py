"""Notification endpoints — unread count, list, mark as read."""
import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.auth import get_current_user
from app.models.user import User
from app.schemas.common import PaginationParams
from app.services import lead_service

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


@router.get("/unread-count")
async def unread_count(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get count of unread notifications for the current user."""
    count = await lead_service.get_unread_notification_count(db, current_user)
    return {"count": count}


@router.get("")
async def list_notifications(
    request: Request,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List notifications for the current user (paginated)."""
    pagination = PaginationParams(page=page, size=size)
    items, total = await lead_service.get_notifications(db, current_user, pagination)
    pages = (total + size - 1) // size if total > 0 else 0
    return {"items": items, "total": total, "page": page, "size": size, "pages": pages}


@router.post("/{notification_id}/read")
async def mark_read(
    notification_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Mark a single notification as read."""
    return await lead_service.mark_notification_read(db, notification_id, current_user)


@router.post("/read-all")
async def mark_all_read(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Mark all notifications as read for the current user."""
    return await lead_service.mark_all_notifications_read(db, current_user)
