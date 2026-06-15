"""FastAPI application entry point."""
import uuid
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.core.config import settings
from app.core.limiter import limiter
from app.core.exceptions import AppException, DuplicateRequestException
from app.api import auth, leads, stats, notifications
from app.services.scheduler import start_scheduler, stop_scheduler

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lifespan (startup / shutdown)
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: init DB tables + seed data. Shutdown: stop scheduler."""
    logger.info("Starting up...")

    # Create tables
    from app.core.database import engine, Base
    from app.models.user import User  # noqa: F401
    from app.models.lead import Lead  # noqa: F401
    from app.models.follow_up import FollowUp  # noqa: F401
    from app.models.idempotency import IdempotencyKey  # noqa: F401
    from app.models.notification import Notification  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Run migrations for columns added after initial table creation
        from sqlalchemy import text
        await conn.execute(text(
            "ALTER TABLE leads ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMP WITH TIME ZONE"
        ))

    # Seed data
    from app.core.database import async_session_factory
    from app.core.security import hash_password
    from app.models.user import User, UserRole
    from app.models.lead import Lead, LeadStatus, LeadSource, LeadIntention

    async with async_session_factory() as db:
        # Check if already seeded
        from sqlalchemy import select, func
        result = await db.execute(select(func.count()).select_from(User))
        user_count = result.scalar()
        if user_count == 0:
            logger.info("Seeding initial data...")

            # Create users
            users = [
                User(
                    id=uuid.uuid4(),
                    name="张经理",
                    email="manager@test.com",
                    role=UserRole.MANAGER,
                    hashed_password=hash_password("manager123"),
                    quota_limit=100,
                ),
                User(
                    id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
                    name="李销售",
                    email="sales1@test.com",
                    role=UserRole.SALES,
                    hashed_password=hash_password("sales123"),
                    quota_limit=50,
                ),
                User(
                    id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
                    name="王销售",
                    email="sales2@test.com",
                    role=UserRole.SALES,
                    hashed_password=hash_password("sales123"),
                    quota_limit=50,
                ),
                User(
                    id=uuid.UUID("33333333-3333-3333-3333-333333333333"),
                    name="赵销售",
                    email="sales3@test.com",
                    role=UserRole.SALES,
                    hashed_password=hash_password("sales123"),
                    quota_limit=50,
                ),
            ]
            db.add_all(users)

            # Create 20 pool leads
            lead_data = [
                {"parent_name": "王爸爸", "phone": "13812340001", "child_grade": "小学五年级", "source": LeadSource.DOUYIN, "intention": LeadIntention.HIGH},
                {"parent_name": "刘妈妈", "phone": "13956780002", "child_grade": "初中二年级", "source": LeadSource.WECHAT, "intention": LeadIntention.HIGH},
                {"parent_name": "张爸爸", "phone": "13698760003", "child_grade": "高中一年级", "source": LeadSource.BAIDU, "intention": LeadIntention.MEDIUM},
                {"parent_name": "陈妈妈", "phone": "13567890004", "child_grade": "小学三年级", "source": LeadSource.REFERRAL, "intention": LeadIntention.HIGH},
                {"parent_name": "杨爸爸", "phone": "15834560005", "child_grade": "初中一年级", "source": LeadSource.DOUYIN, "intention": LeadIntention.MEDIUM},
                {"parent_name": "周妈妈", "phone": "17788990006", "child_grade": "小学六年级", "source": LeadSource.WECHAT, "intention": LeadIntention.LOW},
                {"parent_name": "吴爸爸", "phone": "18823450007", "child_grade": "高中二年级", "source": LeadSource.OFFLINE, "intention": LeadIntention.HIGH},
                {"parent_name": "郑妈妈", "phone": "13345670008", "child_grade": "初中三年级", "source": LeadSource.BAIDU, "intention": LeadIntention.MEDIUM},
                {"parent_name": "冯爸爸", "phone": "15212340009", "child_grade": "小学四年级", "source": LeadSource.REFERRAL, "intention": LeadIntention.LOW},
                {"parent_name": "孙妈妈", "phone": "18678900010", "child_grade": "高中三年级", "source": LeadSource.DOUYIN, "intention": LeadIntention.HIGH},
                {"parent_name": "赵爸爸", "phone": "13123450011", "child_grade": "小学二年级", "source": LeadSource.WECHAT, "intention": LeadIntention.MEDIUM},
                {"parent_name": "钱妈妈", "phone": "15678900012", "child_grade": "初中二年级", "source": LeadSource.OFFLINE, "intention": LeadIntention.HIGH},
                {"parent_name": "何爸爸", "phone": "13765430013", "child_grade": "高中一年级", "source": LeadSource.BAIDU, "intention": LeadIntention.LOW},
                {"parent_name": "吕妈妈", "phone": "18987650014", "child_grade": "小学一年级", "source": LeadSource.DOUYIN, "intention": LeadIntention.MEDIUM},
                {"parent_name": "施爸爸", "phone": "15543210015", "child_grade": "初中三年级", "source": LeadSource.REFERRAL, "intention": LeadIntention.HIGH},
                {"parent_name": "许妈妈", "phone": "13211110016", "child_grade": "高中二年级", "source": LeadSource.WECHAT, "intention": LeadIntention.MEDIUM},
                {"parent_name": "林爸爸", "phone": "18098760017", "child_grade": "小学五年级", "source": LeadSource.OFFLINE, "intention": LeadIntention.LOW},
                {"parent_name": "黄妈妈", "phone": "15789010018", "child_grade": "初中一年级", "source": LeadSource.BAIDU, "intention": LeadIntention.HIGH},
                {"parent_name": "曹爸爸", "phone": "13456780019", "child_grade": "小学三年级", "source": LeadSource.DOUYIN, "intention": LeadIntention.MEDIUM},
                {"parent_name": "谢妈妈", "phone": "19123450020", "child_grade": "高中三年级", "source": LeadSource.REFERRAL, "intention": LeadIntention.HIGH},
            ]
            for i, ld in enumerate(lead_data):
                db.add(Lead(
                    id=uuid.UUID(f"00000000-0000-0000-0000-{i:012d}"),
                    parent_name=ld["parent_name"],
                    phone=ld["phone"],
                    child_grade=ld["child_grade"],
                    source=ld["source"],
                    intention_level=ld["intention"],
                    status=LeadStatus.POOL,
                ))

            await db.commit()
            logger.info(f"Seeded {len(users)} users and {len(lead_data)} leads.")

    # Start scheduler
    start_scheduler()
    logger.info("Startup complete.")

    yield

    # Shutdown
    stop_scheduler()
    await engine.dispose()


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------
app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    lifespan=lifespan,
)

# CORS (allow frontend dev server & docker)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173", "http://frontend:80", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Rate limiter
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# ---------------------------------------------------------------------------
# Middleware: request timing & trace ID
# ---------------------------------------------------------------------------
@app.middleware("http")
async def add_trace_id(request: Request, call_next):
    trace_id = str(uuid.uuid4())[:8]
    request.state.trace_id = trace_id
    start_time = time.time()
    response = await call_next(request)
    response.headers["X-Trace-ID"] = trace_id
    response.headers["X-Process-Time"] = f"{(time.time() - start_time) * 1000:.0f}ms"
    return response


# ---------------------------------------------------------------------------
# Global exception handler
# ---------------------------------------------------------------------------
@app.exception_handler(AppException)
async def app_exception_handler(request: Request, exc: AppException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": exc.code,
            "message": exc.message,
            "trace_id": getattr(request.state, "trace_id", None),
        },
    )


@app.exception_handler(DuplicateRequestException)
async def duplicate_handler(request: Request, exc: DuplicateRequestException):
    """For idempotency duplicates, return the original result."""
    if exc.existing_result:
        return JSONResponse(status_code=exc.status_code, content=exc.existing_result)
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.code, "message": exc.message},
    )


@app.exception_handler(Exception)
async def unhandled_handler(request: Request, exc: Exception):
    """Catch-all: return structured 500, never leak stack traces."""
    logger.exception("Unhandled error")
    return JSONResponse(
        status_code=500,
        content={
            "code": "INTERNAL_ERROR",
            "message": "服务器内部错误，请稍后重试",
            "trace_id": getattr(request.state, "trace_id", None),
        },
    )


# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------
app.include_router(auth.router)
app.include_router(leads.router)
app.include_router(stats.router)
app.include_router(notifications.router)


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------
@app.get("/api/health")
async def health():
    return {"status": "ok"}
