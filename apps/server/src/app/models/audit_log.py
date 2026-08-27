"""
DC-005 -- Audit Trail Record (docs/LLM_Gateway_Data_Contracts_V1.0.md §6).

POC storage: SQLite table `audit_log`, append-only (application layer never issues
UPDATE/DELETE against this table). PROD: PostgreSQL with UPDATE/DELETE revoked
from the app role; retained 7 years.
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import String, DateTime, JSON, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AuditLog(Base):
    __tablename__ = "audit_log"

    audit_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    event_type: Mapped[str] = mapped_column(String(50))
    actor_user_id: Mapped[str] = mapped_column(String(36))
    actor_role: Mapped[str] = mapped_column(String(20))
    actor_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    resource_type: Mapped[str] = mapped_column(String(50))
    resource_id: Mapped[str] = mapped_column(String(200))
    previous_value: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    new_value: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    change_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    request_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
