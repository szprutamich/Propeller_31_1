"""
DC-002 -- Model Registry (docs/LLM_Gateway_Data_Contracts_V1.0.md §3).

POC storage: SQLite table `models` (PROD: PostgreSQL + Redis 30s read-through cache).
"""
from datetime import datetime, timezone
from sqlalchemy import String, Boolean, Integer, Numeric, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ModelRegistry(Base):
    __tablename__ = "models"

    model_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(200))
    provider: Mapped[str] = mapped_column(String(50))
    family: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(10), default="active")  # active | inactive
    region: Mapped[str] = mapped_column(String(50), default="global")

    cost_per_1k_input_tokens: Mapped[float] = mapped_column(Numeric(10, 6), default=0.0)
    cost_per_1k_output_tokens: Mapped[float] = mapped_column(Numeric(10, 6), default=0.0)
    typical_latency_ms: Mapped[int] = mapped_column(Integer, default=1000)
    context_window_tokens: Mapped[int] = mapped_column(Integer, default=8192)

    supports_streaming: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_function_calling: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_vision: Mapped[bool] = mapped_column(Boolean, default=False)

    # NFR scores 0.000 - 1.000, higher is better
    nfr_score_latency: Mapped[float] = mapped_column(Numeric(4, 3), default=0.5)
    nfr_score_cost: Mapped[float] = mapped_column(Numeric(4, 3), default=0.5)
    nfr_score_accuracy: Mapped[float] = mapped_column(Numeric(4, 3), default=0.5)

    # openrouter model slug used for actual calls, e.g. "mistralai/mistral-7b-instruct:free"
    provider_model_slug: Mapped[str] = mapped_column(String(200))

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)
