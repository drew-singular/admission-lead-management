"""Application configuration via environment variables."""
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """App settings loaded from env / .env."""

    # App
    APP_NAME: str = "Lead Management System"
    DEBUG: bool = False
    SECRET_KEY: str = "change-me-in-production-use-a-real-secret-key"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480  # 8 hours

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://leaduser:leadpass@db:5432/leaddb"
    DATABASE_URL_SYNC: str = "postgresql+psycopg2://leaduser:leadpass@db:5432/leaddb"

    # Rate Limiting (per-user limits; tune downward in production)
    CLAIM_RATE_LIMIT: str = "200/second"    # Allow concurrent test; set to ~1/second in prod
    FOLLOWUP_RATE_LIMIT: str = "200/second"  # Allow concurrent test; set to ~3/second in prod

    # Scheduler
    RECYCLE_HOURS: int = 24  # Hours before auto-recycle (tunable for testing)
    RECYCLE_INTERVAL_MINUTES: int = 1  # How often the scheduler checks

    # Admin pre-seeded accounts (for seed script reference)
    ADMIN_EMAIL: str = "admin@test.com"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
