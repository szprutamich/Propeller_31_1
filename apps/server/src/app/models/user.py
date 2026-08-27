"""
DC-003 -- User and Tier Record (docs/LLM_Gateway_Data_Contracts_V1.0.md §4).

POC storage: SQLite table `users` (PROD: PostgreSQL + Redis quota/tier cache).
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Boolean, Integer, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    display_name: Mapped[str] = mapped_column(String(200))
    contact_email: Mapped[str] = mapped_column(String(320))
    notification_webhook: Mapped[str | None] = mapped_column(String(500), nullable=True)

    tier: Mapped[str] = mapped_column(String(20), default="free")  # free|basic|pro|enterprise
    status: Mapped[str] = mapped_column(String(10), default="active")  # active|inactive

    api_key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    api_key_prefix: Mapped[str] = mapped_column(String(20))
    api_key_created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    api_key_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    api_key_revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # grace-period rotation support
    previous_api_key_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    previous_key_revokes_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    quota_daily_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quota_monthly_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)

    role: Mapped[str] = mapped_column(String(20), default="user")  # user|admin|read-only (for JWT-issued config users)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
