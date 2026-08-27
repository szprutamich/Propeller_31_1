"""
DC-001 -- Per-Request Record (docs/LLM_Gateway_Data_Contracts_V1.0.md §2).

POC storage: SQLite table `requests` (PROD: PostgreSQL, partitioned by month).
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Integer, Numeric, Boolean, DateTime, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class RequestLog(Base):
    __tablename__ = "requests"

    request_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    api_key_prefix: Mapped[str] = mapped_column(String(20))

    requested_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    status: Mapped[str] = mapped_column(String(20))  # success|error|timeout|queued|dead_lettered
    model_used: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    provider_used: Mapped[str | None] = mapped_column(String(50), nullable=True)

    nfr_latency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    nfr_cost: Mapped[str | None] = mapped_column(String(10), nullable=True)
    nfr_accuracy: Mapped[str | None] = mapped_column(String(15), nullable=True)
    selected_reason: Mapped[str | None] = mapped_column(String(50), nullable=True)

    cache_hit: Mapped[bool] = mapped_column(Boolean, default=False)
    similarity_score: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    cache_age_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)

    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_usd: Mapped[float | None] = mapped_column(Numeric(12, 8), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gateway_overhead_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    failover_attempts: Mapped[int] = mapped_column(Integer, default=0)
    failover_chain: Mapped[list | None] = mapped_column(JSON, nullable=True)

    queue_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    tier_at_request: Mapped[str | None] = mapped_column(String(20), nullable=True)
