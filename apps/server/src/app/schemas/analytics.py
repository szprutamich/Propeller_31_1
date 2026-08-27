"""Schemas for /v1/analytics/* per docs/LLM_Gateway_API_Contract_V1.0.md §9."""
from typing import Optional, Any
from pydantic import BaseModel, Field


class Kpis(BaseModel):
    total_requests: int
    cache_hit_rate_percent: float
    average_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    estimated_cost_usd: float
    estimated_savings_usd: float
    error_rate_percent: float
    active_models: int
    total_tokens: int


class ModelDistributionEntry(BaseModel):
    model: str
    provider: str
    request_count: int
    percent: float


class TierDistributionEntry(BaseModel):
    tier: str
    request_count: int
    percent: float


class TimeSeriesPoint(BaseModel):
    timestamp: str
    requests: int
    p95_latency_ms: float
    cache_hit_rate_percent: float


class AnalyticsMetricsResponse(BaseModel):
    window: str
    from_: str = Field(serialization_alias="from")
    to: str
    kpis: Kpis
    model_distribution: list[ModelDistributionEntry]
    tier_distribution: list[TierDistributionEntry]
    time_series: list[TimeSeriesPoint]

    class Config:
        populate_by_name = True


class ConversationTurn(BaseModel):
    role: str
    content: str
    sql_used: Optional[str] = None


class AnalyticsChatRequest(BaseModel):
    question: str
    session_id: Optional[str] = None
    conversation_history: list[ConversationTurn] = []


class ChartSpec(BaseModel):
    type: str
    x_axis: str
    y_axis: str
    title: str


class AnalyticsChatResponse(BaseModel):
    session_id: str
    answer: str
    sql_used: Optional[str] = None
    data: list[dict[str, Any]]
    chart: Optional[ChartSpec] = None
    query_intent: str
    confidence: float
    latency_ms: int
