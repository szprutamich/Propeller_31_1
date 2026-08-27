"""
DC-004 -- Routing and Configuration (docs/LLM_Gateway_Data_Contracts_V1.0.md §5).

POC storage: SQLite table `routing_config`, append-only versioning (PROD: PostgreSQL
+ Redis `routing:active` snapshot, 30s propagation SLA).
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Integer, Boolean, DateTime, Numeric, JSON, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class RoutingConfig(Base):
    __tablename__ = "routing_config"

    config_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    version: Mapped[int] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)

    failover_chain: Mapped[list] = mapped_column(JSON)
    nfr_mapping: Mapped[list] = mapped_column(JSON)
    similarity_threshold: Mapped[float] = mapped_column(Numeric(4, 3), default=0.95)
    scoring_weights: Mapped[dict] = mapped_column(JSON)  # {"latency":0.3,"cost":0.4,"accuracy":0.3}
    custom_rules: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    created_by: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    change_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
