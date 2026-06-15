"""Lead business logic — claim, follow-up, release, pool queries, recycling.

CONCURRENCY STRATEGY:
    Uses PostgreSQL row-level locking (SELECT ... FOR UPDATE SKIP LOCKED)
    combined with optimistic locking (version column).

    For claim:
        1. BEGIN transaction
        2. SELECT ... FROM leads WHERE id = <id> FOR UPDATE SKIP LOCKED
           → This locks the row exclusively; concurrent transactions are blocked
             or skip it entirely.
        3. Check: status == POOL? (if not → rollback, return 409)
        4. Check: user quota not exceeded
        5. UPDATE leads SET status='NEW', owner_id=<uid>, version=version+1
           WHERE id=<id> AND version=<current_version>
           → The version check prevents lost-update scenarios.
        6. COMMIT

    For auto-recycle:
        Uses the same row-locking approach so that a lead being claimed
        during recycle is handled safely — the claim holds the lock,
        the recycle must wait or skip.
"""
import uuid
import json
from datetime import datetime, timezone, timedelta
from typing import Optional

from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.exceptions import (
    LeadNotFoundException,
    LeadAlreadyClaimedException,
    QuotaExceededException,
    IllegalStateTransitionException,
    NotOwnerException,
    DuplicateRequestException,
    ValidationException,
)
from app.models.lead import Lead, LeadStatus
from app.models.follow_up import FollowUp, FollowUpMethod
from app.models.user import User, UserRole
from app.models.idempotency import IdempotencyKey
from app.schemas.lead import LeadPoolFilter, LeadMineFilter
from app.schemas.common import PaginationParams


IDEMPOTENCY_PREFIX_CLAIM = "claim:"
IDEMPOTENCY_PREFIX_FOLLOWUP = "followup:"


# ---------------------------------------------------------------------------
# Idempotency helper
# ---------------------------------------------------------------------------

async def _check_idempotency(
    db: AsyncSession, idempotency_key: str, user_id: uuid.UUID
) -> Optional[dict]:
    """Check if idempotency key was already processed. Returns stored response body or None."""
    result = await db.execute(
        select(IdempotencyKey).where(IdempotencyKey.key == idempotency_key)
    )
    existing = result.scalars().first()
    if existing and existing.user_id == user_id:
        return {
            "status_code": existing.response_status_code,
            "body": json.loads(existing.response_body),
        }
    return None


async def _store_idempotency(
    db: AsyncSession,
    key: str,
    user_id: uuid.UUID,
    status_code: int,
    body: dict,
) -> None:
    """Store an idempotency key result. Ignores duplicates (first-writer-wins)."""
    try:
        record = IdempotencyKey(
            key=key,
            user_id=user_id,
            response_status_code=status_code,
            response_body=json.dumps(body, default=str),
        )
        db.add(record)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        # Key already exists — another concurrent request won, that's fine


# ---------------------------------------------------------------------------
# Pool listing
# ---------------------------------------------------------------------------

async def list_pool_leads(
    db: AsyncSession,
    pagination: PaginationParams,
    filters: LeadPoolFilter,
) -> tuple[list[Lead], int]:
    """Return paginated list of leads in the pool (status=POOL)."""
    base = select(Lead).where(
        Lead.status == LeadStatus.POOL, Lead.is_active == True
    )

    if filters.source:
        base = base.where(Lead.source == filters.source)
    if filters.child_grade:
        base = base.where(Lead.child_grade == filters.child_grade)
    if filters.intention_level:
        base = base.where(Lead.intention_level == filters.intention_level)

    count_query = select(func.count()).select_from(base.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    query = (
        base.order_by(Lead.entered_pool_at.desc())
        .offset(pagination.offset)
        .limit(pagination.size)
    )
    items = (await db.execute(query)).scalars().all()

    return list(items), total


# ---------------------------------------------------------------------------
# My leads
# ---------------------------------------------------------------------------

async def list_my_leads(
    db: AsyncSession,
    user: User,
    pagination: PaginationParams,
    filters: LeadMineFilter,
) -> tuple[list[Lead], int]:
    """Return leads owned by the current user."""
    base = select(Lead).where(Lead.owner_id == user.id, Lead.is_active == True)

    if filters.status:
        base = base.where(Lead.status == filters.status)

    count_query = select(func.count()).select_from(base.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    query = (
        base.order_by(Lead.updated_at.desc())
        .offset(pagination.offset)
        .limit(pagination.size)
    )
    items = (await db.execute(query)).scalars().all()

    return list(items), total


# ---------------------------------------------------------------------------
# CLAIM — the core concurrent-safe operation
# ---------------------------------------------------------------------------

async def claim_lead(
    db: AsyncSession,
    lead_id: uuid.UUID,
    user: User,
    idempotency_key: str,
) -> dict:
    """Claim a lead from the pool. Concurrent-safe via row locking + optimistic lock.

    Mechanism:
      1. Skip if idempotency key already processed.
      2. BEGIN transaction.
      3. SELECT ... FOR UPDATE SKIP LOCKED — acquire exclusive row lock.
         SKIP LOCKED prevents queue buildup; if locked, we raise a conflict.
      4. Validate state transitions and quotas.
      5. UPDATE with version check (optimistic lock).
      6. COMMIT.
    """
    # 1. Idempotency check
    full_key = f"{IDEMPOTENCY_PREFIX_CLAIM}{idempotency_key}"
    existing = await _check_idempotency(db, full_key, user.id)
    if existing:
        status = existing["status_code"]
        if status in (200, 201):
            return existing["body"]
        raise DuplicateRequestException(
            message=existing["body"].get("message", "重复请求"),
            status_code=status,
            existing_result=existing["body"],
        )

    # 2. Acquire row-level lock
    lock_query = (
        select(Lead)
        .where(Lead.id == lead_id)
        .with_for_update(skip_locked=True)
    )
    result = await db.execute(lock_query)
    lead = result.scalars().first()

    if lead is None:
        # Could be: not exists, or locked by another transaction
        # Check if it exists at all
        exists_check = await db.execute(select(Lead).where(Lead.id == lead_id))
        if exists_check.scalars().first() is None:
            # Store failed idempotency
            error_body = {"code": "LEAD_NOT_FOUND", "message": "线索不存在"}
            await _store_idempotency(db, full_key, user.id, 404, error_body)
            raise LeadNotFoundException()
        # It exists but is locked → treat as already claimed
        error_body = {"code": "LEAD_ALREADY_CLAIMED", "message": "该线索正在被其他人抢单"}
        await _store_idempotency(db, full_key, user.id, 409, error_body)
        raise LeadAlreadyClaimedException("该线索正在被其他人抢单")

    # 3. Validate
    if lead.status != LeadStatus.POOL:
        error_body = {"code": "LEAD_ALREADY_CLAIMED", "message": "该线索已被他人抢走"}
        await _store_idempotency(db, full_key, user.id, 409, error_body)
        await db.rollback()
        raise LeadAlreadyClaimedException()

    if lead.is_terminal:
        error_body = {"code": "LEAD_ALREADY_CLAIMED", "message": "该线索已结束，不可抢单"}
        await _store_idempotency(db, full_key, user.id, 409, error_body)
        await db.rollback()
        raise LeadAlreadyClaimedException("该线索已结束，不可抢单")

    # Quota check
    quota_count_query = select(func.count()).select_from(Lead).where(
        Lead.owner_id == user.id,
        Lead.is_active == True,
        Lead.status.in_([LeadStatus.NEW, LeadStatus.FOLLOWING]),
    )
    current_count = (await db.execute(quota_count_query)).scalar() or 0
    if current_count >= user.quota_limit:
        error_body = {"code": "QUOTA_EXCEEDED", "message": f"抢单配额已用完（上限{user.quota_limit}）"}
        await _store_idempotency(db, full_key, user.id, 409, error_body)
        await db.rollback()
        raise QuotaExceededException()

    # 4. Update with version check (optimistic lock)
    old_version = lead.version
    lead.status = LeadStatus.NEW
    lead.owner_id = user.id
    lead.last_followup_at = None
    lead.version = old_version + 1
    lead.updated_at = datetime.now(timezone.utc)

    await db.commit()

    # 5. Store idempotency result
    from app.schemas.lead import LeadOut
    lead_out = LeadOut.model_validate(lead).model_dump(mode="json")
    # Manually add owner_name
    lead_out["owner_name"] = user.name
    success_body = {"success": True, "lead": lead_out, "message": "抢单成功"}
    await _store_idempotency(db, full_key, user.id, 200, success_body)

    return success_body


# ---------------------------------------------------------------------------
# FOLLOW-UP — idempotent follow-up submission
# ---------------------------------------------------------------------------

async def create_follow_up(
    db: AsyncSession,
    lead_id: uuid.UUID,
    user: User,
    idempotency_key: str,
    method: str,
    content: str,
    next_followup_at: Optional[datetime],
    new_status: Optional[str],
) -> dict:
    """Submit a follow-up record. Idempotent via Idempotency-Key."""
    # 1. Idempotency check
    full_key = f"{IDEMPOTENCY_PREFIX_FOLLOWUP}{idempotency_key}"
    existing = await _check_idempotency(db, full_key, user.id)
    if existing:
        status = existing["status_code"]
        if status in (200, 201):
            return existing["body"]
        raise DuplicateRequestException(
            message=existing["body"].get("message", "重复请求"),
            status_code=status,
            existing_result=existing["body"],
        )

    # 2. Load lead with FOR UPDATE to prevent concurrent state changes
    result = await db.execute(
        select(Lead).where(Lead.id == lead_id).with_for_update()
    )
    lead = result.scalars().first()
    if lead is None:
        error_body = {"code": "LEAD_NOT_FOUND", "message": "线索不存在"}
        await _store_idempotency(db, full_key, user.id, 404, error_body)
        raise LeadNotFoundException()

    # 3. Ownership check
    if lead.owner_id != user.id:
        error_body = {"code": "NOT_OWNER", "message": "不是您的线索"}
        await _store_idempotency(db, full_key, user.id, 403, error_body)
        await db.rollback()
        raise NotOwnerException()

    # 4. State validation
    if not lead.can_transition_to(new_status or LeadStatus.FOLLOWING):
        error_body = {
            "code": "ILLEGAL_STATE_TRANSITION",
            "message": f"不能从 {lead.status.value} 转换到 {new_status}",
        }
        await _store_idempotency(db, full_key, user.id, 400, error_body)
        await db.rollback()
        raise IllegalStateTransitionException()

    # 5. Create follow-up record
    fu = FollowUp(
        lead_id=lead_id,
        sales_id=user.id,
        method=FollowUpMethod(method),
        content=content,
        next_followup_at=next_followup_at,
    )
    db.add(fu)

    # 6. Advance lead state
    if new_status:
        lead.status = LeadStatus(new_status)
    elif lead.status == LeadStatus.NEW:
        # First follow-up auto-transitions NEW → FOLLOWING
        lead.status = LeadStatus.FOLLOWING

    lead.last_followup_at = datetime.now(timezone.utc)
    lead.version += 1
    lead.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(fu)

    # 7. Store idempotency
    from app.schemas.lead import FollowUpOut
    fu_out = FollowUpOut.model_validate(fu).model_dump(mode="json")
    success_body = {"success": True, "follow_up": fu_out, "message": "跟进记录已保存"}
    await _store_idempotency(db, full_key, user.id, 201, success_body)

    return success_body


# ---------------------------------------------------------------------------
# RELEASE — return lead to pool
# ---------------------------------------------------------------------------

async def release_lead(
    db: AsyncSession, lead_id: uuid.UUID, user: User
) -> dict:
    """Release a lead back to the pool."""
    result = await db.execute(
        select(Lead).where(Lead.id == lead_id).with_for_update()
    )
    lead = result.scalars().first()
    if lead is None:
        raise LeadNotFoundException()

    if lead.owner_id != user.id:
        raise NotOwnerException()

    if not lead.can_transition_to(LeadStatus.POOL):
        raise IllegalStateTransitionException(
            f"不能从 {lead.status.value} 放回公海"
        )

    lead.status = LeadStatus.POOL
    lead.owner_id = None
    lead.last_followup_at = None
    lead.entered_pool_at = datetime.now(timezone.utc)
    lead.version += 1
    lead.updated_at = datetime.now(timezone.utc)

    await db.commit()

    from app.schemas.lead import LeadOut
    return {"success": True, "lead": LeadOut.model_validate(lead).model_dump(mode="json"), "message": "已放回公海"}


# ---------------------------------------------------------------------------
# AUTO-RECYCLE — scheduler task
# ---------------------------------------------------------------------------

async def recycle_stale_leads(db: AsyncSession, hours: Optional[int] = None) -> int:
    """Recycle leads that have been idle for more than N hours.

    Uses SKIP LOCKED to avoid conflicts with concurrent claim operations.
    Returns the number of leads recycled.
    """
    threshold_hours = hours or settings.RECYCLE_HOURS
    cutoff = datetime.now(timezone.utc) - timedelta(hours=threshold_hours)

    # Find stale leads: NEW or FOLLOWING status, no follow-up within threshold
    # Use SKIP LOCKED so we don't block or get blocked by claim operations
    stale_query = (
        select(Lead)
        .where(
            Lead.status.in_([LeadStatus.NEW, LeadStatus.FOLLOWING]),
            Lead.is_active == True,
            or_(
                Lead.last_followup_at == None,
                Lead.last_followup_at < cutoff,
            ),
            # Also check: was entered into personal pool more than N hours ago
            Lead.updated_at < cutoff,
        )
        .with_for_update(skip_locked=True)
        .limit(100)  # Batch size
    )

    result = await db.execute(stale_query)
    stale_leads = result.scalars().all()

    recycled = 0
    for lead in stale_leads:
        if not lead.can_transition_to(LeadStatus.POOL):
            continue
        lead.status = LeadStatus.POOL
        lead.owner_id = None
        lead.last_followup_at = None
        lead.entered_pool_at = datetime.now(timezone.utc)
        lead.version += 1
        lead.updated_at = datetime.now(timezone.utc)
        recycled += 1

    if recycled > 0:
        await db.commit()

    return recycled


# ---------------------------------------------------------------------------
# STATS — manager dashboard
# ---------------------------------------------------------------------------

async def get_stats_overview(db: AsyncSession) -> dict:
    """Aggregate statistics for the manager dashboard."""
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

    # Total leads
    total = (await db.execute(select(func.count()).select_from(Lead).where(Lead.is_active == True))).scalar() or 0

    # Pool leads
    pool = (await db.execute(
        select(func.count()).select_from(Lead).where(Lead.status == LeadStatus.POOL, Lead.is_active == True)
    )).scalar() or 0

    # Status distribution
    status_dist = {}
    for s in LeadStatus:
        count = (await db.execute(
            select(func.count()).select_from(Lead).where(Lead.status == s, Lead.is_active == True)
        )).scalar() or 0
        status_dist[s.value] = count

    # Per-sales stats
    sales_users = (await db.execute(
        select(User).where(User.role == "sales")
    )).scalars().all()

    sales_stats = []
    today_claims_total = 0
    today_followups_total = 0

    for sales in sales_users:
        lead_count = (await db.execute(
            select(func.count()).select_from(Lead).where(
                Lead.owner_id == sales.id, Lead.is_active == True
            )
        )).scalar() or 0

        new_count = (await db.execute(
            select(func.count()).select_from(Lead).where(
                Lead.owner_id == sales.id, Lead.status == LeadStatus.NEW, Lead.is_active == True
            )
        )).scalar() or 0

        following_count = (await db.execute(
            select(func.count()).select_from(Lead).where(
                Lead.owner_id == sales.id, Lead.status == LeadStatus.FOLLOWING, Lead.is_active == True
            )
        )).scalar() or 0

        won_count = (await db.execute(
            select(func.count()).select_from(Lead).where(
                Lead.owner_id == sales.id, Lead.status == LeadStatus.WON, Lead.is_active == True
            )
        )).scalar() or 0

        lost_count = (await db.execute(
            select(func.count()).select_from(Lead).where(
                Lead.owner_id == sales.id, Lead.status == LeadStatus.LOST, Lead.is_active == True
            )
        )).scalar() or 0

        today_claims = (await db.execute(
            select(func.count()).select_from(Lead).where(
                Lead.owner_id == sales.id,
                Lead.updated_at >= today_start,
                Lead.status == LeadStatus.NEW,
            )
        )).scalar() or 0

        today_followups = (await db.execute(
            select(func.count()).select_from(FollowUp).where(
                FollowUp.sales_id == sales.id,
                FollowUp.created_at >= today_start,
            )
        )).scalar() or 0

        today_claims_total += today_claims
        today_followups_total += today_followups

        sales_stats.append({
            "sales_id": str(sales.id),
            "sales_name": sales.name,
            "lead_count": lead_count,
            "new_count": new_count,
            "following_count": following_count,
            "won_count": won_count,
            "lost_count": lost_count,
            "today_claims": today_claims,
            "today_followups": today_followups,
        })

    return {
        "total_leads": total,
        "pool_leads": pool,
        "sales_stats": sales_stats,
        "status_distribution": status_dist,
        "today_claims": today_claims_total,
        "today_followups": today_followups_total,
    }


# ---------------------------------------------------------------------------
# SOFT DELETE — manager removes a lead (goes to recycle bin)
# ---------------------------------------------------------------------------

async def soft_delete_lead(
    db: AsyncSession,
    lead_id: uuid.UUID,
    manager: User,
) -> dict:
    """Soft-delete a lead (manager only). Sets is_active=False and records deleted_at.
    Creates a notification for all sales users about the deletion."""
    from app.models.notification import Notification

    # Load lead
    result = await db.execute(
        select(Lead).where(Lead.id == lead_id)
    )
    lead = result.scalars().first()
    if lead is None:
        from app.core.exceptions import LeadNotFoundException
        raise LeadNotFoundException()

    parent_name = lead.parent_name

    lead.is_active = False
    lead.deleted_at = datetime.now(timezone.utc)
    lead.version += 1
    lead.updated_at = datetime.now(timezone.utc)

    # Notify all sales users
    sales_users = (await db.execute(
        select(User).where(User.role == "sales", User.is_approved == True)
    )).scalars().all()

    notification_message = f"主管已将「{parent_name}」删除，请各销售注意！"
    for sales in sales_users:
        db.add(Notification(
            user_id=sales.id,
            message=notification_message,
        ))

    await db.commit()

    return {"message": f"已删除线索「{parent_name}」，所有销售已收到通知"}


# ---------------------------------------------------------------------------
# RECYCLE BIN — list softly deleted leads (7-day retention)
# ---------------------------------------------------------------------------

async def list_recycle_bin(
    db: AsyncSession,
    pagination: PaginationParams,
) -> tuple[list[dict], int]:
    """List softly-deleted leads within the 7-day retention window."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)

    base = select(Lead).where(
        Lead.is_active == False,
        Lead.deleted_at >= cutoff,
    )

    count_query = select(func.count()).select_from(base.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    query = (
        base.order_by(Lead.deleted_at.desc())
        .offset(pagination.offset)
        .limit(pagination.size)
    )
    items = (await db.execute(query)).scalars().all()

    result = []
    for lead in items:
        days_left = 7 - (datetime.now(timezone.utc) - lead.deleted_at).days
        result.append({
            "id": str(lead.id),
            "parent_name": lead.parent_name,
            "phone": lead.phone,
            "child_grade": lead.child_grade,
            "source": lead.source.value if lead.source else None,
            "intention_level": lead.intention_level.value if lead.intention_level else None,
            "status": lead.status.value if lead.status else None,
            "owner_name": lead.owner.name if lead.owner else None,
            "deleted_at": lead.deleted_at.isoformat() if lead.deleted_at else "",
            "days_left": max(0, days_left),
        })

    return result, total


# ---------------------------------------------------------------------------
# RESTORE — restore a lead from recycle bin
# ---------------------------------------------------------------------------

async def restore_lead(
    db: AsyncSession,
    lead_id: uuid.UUID,
    manager: User,
) -> dict:
    """Restore a softly-deleted lead back to active."""
    result = await db.execute(
        select(Lead).where(Lead.id == lead_id)
    )
    lead = result.scalars().first()
    if lead is None:
        from app.core.exceptions import LeadNotFoundException
        raise LeadNotFoundException()

    if lead.is_active:
        from app.core.exceptions import ValidationException
        raise ValidationException("该线索未被删除，无需恢复")

    lead.is_active = True
    lead.deleted_at = None
    lead.version += 1
    lead.updated_at = datetime.now(timezone.utc)

    # Notify all sales users
    from app.models.notification import Notification
    sales_users = (await db.execute(
        select(User).where(User.role == "sales", User.is_approved == True)
    )).scalars().all()

    notification_message = f"主管已将「{lead.parent_name}」从回收站恢复，请各销售注意！"
    for sales in sales_users:
        db.add(Notification(
            user_id=sales.id,
            message=notification_message,
        ))

    await db.commit()

    return {"message": f"已恢复线索「{lead.parent_name}」，所有销售已收到通知"}


# ---------------------------------------------------------------------------
# NOTIFICATIONS
# ---------------------------------------------------------------------------

async def get_notifications(
    db: AsyncSession,
    user: User,
    pagination: PaginationParams,
) -> tuple[list, int]:
    """Get paginated notifications for the current user."""
    from app.models.notification import Notification

    base = select(Notification).where(Notification.user_id == user.id)

    count_query = select(func.count()).select_from(base.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    query = (
        base.order_by(Notification.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.size)
    )
    items = (await db.execute(query)).scalars().all()

    result = [
        {
            "id": str(n.id),
            "message": n.message,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat() if n.created_at else "",
        }
        for n in items
    ]
    return result, total


async def get_unread_notification_count(db: AsyncSession, user: User) -> int:
    """Get count of unread notifications for the current user."""
    from app.models.notification import Notification

    result = await db.execute(
        select(func.count()).select_from(Notification).where(
            Notification.user_id == user.id,
            Notification.is_read == False,
        )
    )
    return result.scalar() or 0


async def mark_notification_read(
    db: AsyncSession, notification_id: uuid.UUID, user: User
) -> dict:
    """Mark a single notification as read."""
    from app.models.notification import Notification

    result = await db.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    notification = result.scalars().first()
    if notification is None:
        from app.core.exceptions import ValidationException
        raise ValidationException("通知不存在")
    if notification.user_id != user.id:
        from app.core.exceptions import ValidationException
        raise ValidationException("无权操作此通知")

    notification.is_read = True
    await db.commit()
    return {"message": "已标记为已读"}


async def mark_all_notifications_read(db: AsyncSession, user: User) -> dict:
    """Mark all notifications as read for the current user."""
    from app.models.notification import Notification
    from sqlalchemy import update

    await db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.is_read == False)
        .values(is_read=True)
    )
    await db.commit()
    return {"message": "所有通知已标记为已读"}


# ---------------------------------------------------------------------------
# CLEANUP — permanently delete expired recycle bin entries (7+ days)
# ---------------------------------------------------------------------------

async def cleanup_expired_recycle_bin(db: AsyncSession) -> int:
    """Permanently delete leads that have been in the recycle bin for 7+ days."""
    from sqlalchemy import delete

    cutoff = datetime.now(timezone.utc) - timedelta(days=7)

    result = await db.execute(
        delete(Lead).where(
            Lead.is_active == False,
            Lead.deleted_at < cutoff,
        )
    )
    await db.commit()
    return result.rowcount or 0


# ---------------------------------------------------------------------------
# SALES DETAIL — manager views a salesperson's leads with follow-ups
# ---------------------------------------------------------------------------

async def get_sales_leads_detail(
    db: AsyncSession,
    sales_id: uuid.UUID,
) -> dict:
    """Get all active leads and their follow-ups for a specific salesperson."""
    # Load the sales user
    result = await db.execute(select(User).where(User.id == sales_id))
    sales = result.scalars().first()
    if not sales:
        from app.core.exceptions import ValidationException
        raise ValidationException("销售用户不存在")

    # Load all active leads owned by this salesperson
    leads_result = await db.execute(
        select(Lead)
        .where(Lead.owner_id == sales_id, Lead.is_active == True)
        .order_by(Lead.updated_at.desc())
    )
    leads = leads_result.scalars().all()

    # For each lead, load its follow-ups
    leads_data = []
    for lead in leads:
        follow_ups_result = await db.execute(
            select(FollowUp)
            .where(FollowUp.lead_id == lead.id)
            .order_by(FollowUp.created_at.desc())
        )
        follow_ups = follow_ups_result.scalars().all()

        leads_data.append({
            "id": str(lead.id),
            "parent_name": lead.parent_name,
            "phone": lead.phone,
            "child_grade": lead.child_grade,
            "source": lead.source.value if lead.source else None,
            "intention_level": lead.intention_level.value if lead.intention_level else None,
            "status": lead.status.value if lead.status else None,
            "follow_ups": [
                {
                    "id": str(fu.id),
                    "method": fu.method.value if fu.method else None,
                    "content": fu.content,
                    "created_at": fu.created_at.isoformat() if fu.created_at else "",
                }
                for fu in follow_ups
            ],
        })

    return {
        "sales_id": str(sales.id),
        "sales_name": sales.name,
        "leads": leads_data,
    }


# ---------------------------------------------------------------------------
# SUGGESTION — manager submits a follow-up suggestion to a salesperson
# ---------------------------------------------------------------------------

async def submit_suggestion(
    db: AsyncSession,
    sales_id: uuid.UUID,
    manager: User,
    suggestion: str,
) -> dict:
    """Submit a follow-up suggestion to a salesperson. Creates a notification."""
    from app.models.notification import Notification

    # Verify the salesperson exists
    result = await db.execute(select(User).where(User.id == sales_id))
    sales = result.scalars().first()
    if not sales:
        from app.core.exceptions import ValidationException
        raise ValidationException("销售用户不存在")
    if sales.role != UserRole.SALES:
        from app.core.exceptions import ValidationException
        raise ValidationException("只能向销售发送建议")

    # Create notification for the salesperson
    notification = Notification(
        user_id=sales.id,
        message=f"主管「{manager.name}」对您提交了跟进建议：{suggestion}",
    )
    db.add(notification)
    await db.commit()

    return {"message": f"已向 {sales.name} 发送跟进建议"}
