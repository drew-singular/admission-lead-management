"""Stats endpoints — manager dashboard data."""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.auth import get_current_user, require_role
from app.models.user import User, UserRole
from app.services import lead_service

router = APIRouter(prefix="/api/stats", tags=["Stats"])


@router.get("/overview")
async def get_overview(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.MANAGER)),
):
    """Get aggregated statistics for the manager dashboard."""
    return await lead_service.get_stats_overview(db)
