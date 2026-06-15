"""Periodic scheduler for auto-recycling stale leads."""
import asyncio
import logging
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import async_session_factory
from app.services.lead_service import recycle_stale_leads, cleanup_expired_recycle_bin

logger = logging.getLogger(__name__)
scheduler = AsyncIOScheduler()


async def _recycle_job():
    """Wrapped job: create its own DB session."""
    async with async_session_factory() as db:
        try:
            count = await recycle_stale_leads(db)
            if count > 0:
                logger.info(f"Auto-recycled {count} stale leads back to pool")
        except Exception:
            logger.exception("Auto-recycle job failed")


async def _cleanup_recycle_bin_job():
    """Wrapped job: permanently delete expired recycle bin entries."""
    async with async_session_factory() as db:
        try:
            count = await cleanup_expired_recycle_bin(db)
            if count > 0:
                logger.info(f"Permanently deleted {count} expired recycle bin leads")
        except Exception:
            logger.exception("Recycle bin cleanup job failed")


def start_scheduler():
    """Start the APScheduler with the recycle and cleanup jobs."""
    scheduler.add_job(
        _recycle_job,
        trigger=IntervalTrigger(minutes=settings.RECYCLE_INTERVAL_MINUTES),
        id="recycle_stale_leads",
        name="Recycle stale leads",
        replace_existing=True,
    )
    scheduler.add_job(
        _cleanup_recycle_bin_job,
        trigger=IntervalTrigger(hours=6),  # Check every 6 hours for expired recycle bin items
        id="cleanup_recycle_bin",
        name="Cleanup expired recycle bin",
        replace_existing=True,
    )
    scheduler.start()
    logger.info(
        f"Scheduler started: recycle every {settings.RECYCLE_INTERVAL_MINUTES}min "
        f"(threshold: {settings.RECYCLE_HOURS}h) + recycle bin cleanup every 6h"
    )


def stop_scheduler():
    """Shutdown the scheduler gracefully."""
    scheduler.shutdown(wait=False)
    logger.info("Scheduler stopped")
