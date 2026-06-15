"""Authentication endpoints."""
from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import verify_password, create_access_token, hash_password
from app.core.exceptions import UnauthorizedException, AccountNotApprovedException
from app.core.auth import get_current_user, require_role
from app.models.user import User, UserRole
from app.schemas.user import (
    LoginRequest, LoginResponse, RegisterRequest, UserInfo, ApprovalUserInfo,
)

router = APIRouter(prefix="/api/auth", tags=["Auth"])


@router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    """Authenticate user and return JWT token."""
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalars().first()

    if not user or not verify_password(body.password, user.hashed_password):
        raise UnauthorizedException("邮箱或密码错误")

    if not user.is_approved:
        raise AccountNotApprovedException()

    token = create_access_token(data={
        "sub": str(user.id),
        "role": user.role.value,
    })

    return LoginResponse(
        access_token=token,
        user=UserInfo.model_validate(user),
    )


@router.post("/register")
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    """Self-register a sales account. Requires manager approval to log in."""
    # Check if email already exists
    existing = await db.execute(select(User).where(User.email == body.email))
    if existing.scalars().first():
        from app.core.exceptions import ValidationException
        raise ValidationException("该邮箱已被注册")

    user = User(
        name=body.name,
        email=body.email,
        role=UserRole.SALES,
        hashed_password=hash_password(body.password),
        quota_limit=50,
        is_approved=False,
    )
    db.add(user)
    await db.commit()

    return {"message": "账号创建成功，请等待主管审批后登录"}


@router.get("/pending-approvals", response_model=list[ApprovalUserInfo])
async def pending_approvals(
    current_user: User = Depends(require_role(UserRole.MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    """List all unapproved user accounts (manager only)."""
    result = await db.execute(
        select(User)
        .where(User.is_approved == False)
        .order_by(User.created_at.desc())
    )
    users = result.scalars().all()
    return [
        ApprovalUserInfo(
            id=str(u.id),
            name=u.name,
            email=u.email,
            role=u.role.value,
            created_at=u.created_at.isoformat() if u.created_at else "",
        )
        for u in users
    ]


@router.get("/pending-approvals-count")
async def pending_approvals_count(
    current_user: User = Depends(require_role(UserRole.MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    """Get count of pending approvals (manager only)."""
    result = await db.execute(
        select(func.count()).select_from(User).where(User.is_approved == False)
    )
    count = result.scalar()
    return {"count": count}


@router.post("/approve/{user_id}")
async def approve_user(
    user_id: str,
    current_user: User = Depends(require_role(UserRole.MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    """Approve a pending user account (manager only)."""
    from uuid import UUID
    result = await db.execute(select(User).where(User.id == UUID(user_id)))
    user = result.scalars().first()
    if not user:
        from app.core.exceptions import ValidationException
        raise ValidationException("用户不存在")
    if user.is_approved:
        from app.core.exceptions import ValidationException
        raise ValidationException("该账号已通过审批")

    user.is_approved = True
    await db.commit()
    return {"message": f"已通过 {user.name} 的账号审批"}


@router.post("/reject/{user_id}")
async def reject_user(
    user_id: str,
    current_user: User = Depends(require_role(UserRole.MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    """Reject and delete a pending user account (manager only)."""
    from uuid import UUID
    result = await db.execute(select(User).where(User.id == UUID(user_id)))
    user = result.scalars().first()
    if not user:
        from app.core.exceptions import ValidationException
        raise ValidationException("用户不存在")
    if user.is_approved:
        from app.core.exceptions import ValidationException
        raise ValidationException("该账号已通过审批，无法拒绝")

    await db.delete(user)
    await db.commit()
    return {"message": f"已拒绝 {user.name} 的账号申请"}


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: str,
    current_user: User = Depends(require_role(UserRole.MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    """Delete a salesperson account (manager only). Cannot delete managers or self."""
    from uuid import UUID
    target_uuid = UUID(user_id)

    if current_user.id == target_uuid:
        from app.core.exceptions import ValidationException
        raise ValidationException("不能注销自己的账号")

    result = await db.execute(select(User).where(User.id == target_uuid))
    user = result.scalars().first()
    if not user:
        from app.core.exceptions import ValidationException
        raise ValidationException("用户不存在")
    if user.role == UserRole.MANAGER:
        from app.core.exceptions import ValidationException
        raise ValidationException("不能注销主管账号")

    await db.delete(user)
    await db.commit()
    return {"message": f"已注销 {user.name} 的账号"}
