"""
GET /v1/analytics/metrics, POST /v1/analytics/chat, GET /v1/analytics/export
(docs/LLM_Gateway_API_Contract_V1.0.md §9).

This is the primary aggregated view for the Cost & Token NFR: `kpis.estimated_cost_usd`,
`kpis.total_tokens`, plus per-model/per-tier cost/token breakdowns.
"""
import csv
import io
import statistics
import time
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.dependencies import JwtPrincipal, get_admin_or_readonly
from app.db.session import get_db
from app.repositories.model_repository import ModelRepository
from app.repositories.request_repository import RequestRepository
from app.schemas.analytics import (
    AnalyticsChatRequest,
    AnalyticsChatResponse,
    AnalyticsMetricsResponse,
    ChartSpec,
    Kpis,
    ModelDistributionEntry,
    TierDistributionEntry,
    TimeSeriesPoint,
)
from app.schemas.common import GatewayError
from app.services.sql_allowlist import SqlValidationError, validate_sql

router = APIRouter()

WINDOW_TO_TIMEDELTA = {
    "1h": timedelta(hours=1), "24h": timedelta(hours=24),
    "7d": timedelta(days=7), "30d": timedelta(days=30),
}


def _p(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    values = sorted(values)
    k = (len(values) - 1) * (pct / 100)
    f, c = int(k), min(int(k) + 1, len(values) - 1)
    if f == c:
        return values[f]
    return values[f] + (values[c] - values[f]) * (k - f)


def _filtered_rows(db: Session, window: str, model: str | None, provider: str | None, tier: str | None):
    delta = WINDOW_TO_TIMEDELTA.get(window, WINDOW_TO_TIMEDELTA["24h"])
    since = datetime.now(timezone.utc) - delta
    rows = RequestRepository(db).list_since(since, limit=100000)
    if model:
        rows = [r for r in rows if r.model_used == model]
    if provider:
        rows = [r for r in rows if r.provider_used == provider]
    if tier:
        rows = [r for r in rows if r.tier_at_request == tier]
    return since, rows


@router.get("/analytics/metrics", response_model=AnalyticsMetricsResponse)
def analytics_metrics(
    window: str = Query(default="24h"),
    model: str | None = Query(default=None),
    provider: str | None = Query(default=None),
    tier: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _principal: JwtPrincipal = Depends(get_admin_or_readonly),
):
    since, rows = _filtered_rows(db, window, model, provider, tier)
    now = datetime.now(timezone.utc)

    total_requests = len(rows)
    cache_hits = sum(1 for r in rows if r.cache_hit)
    latencies = [r.latency_ms for r in rows if r.latency_ms is not None]
    errors = sum(1 for r in rows if r.status not in ("success",))
    total_tokens = sum(r.total_tokens or 0 for r in rows)
    total_cost = sum(float(r.cost_usd or 0) for r in rows)
    # cache hits already have cost_usd == 0; savings = what those hits WOULD have cost.
    # Approximate using average non-cache cost per request as a proxy.
    non_cache_costs = [float(r.cost_usd or 0) for r in rows if not r.cache_hit]
    avg_cost = statistics.mean(non_cache_costs) if non_cache_costs else 0.0
    estimated_savings = round(avg_cost * cache_hits, 6)

    active_models = ModelRepository(db).list_all()
    active_model_count = len([m for m in active_models if m.status == "active"])

    model_counts = Counter((r.model_used, r.provider_used) for r in rows if r.model_used)
    model_distribution = [
        ModelDistributionEntry(
            model=k[0], provider=k[1] or "", request_count=v,
            percent=round(v / total_requests * 100, 2) if total_requests else 0.0,
        )
        for k, v in model_counts.most_common()
    ]

    tier_counts = Counter(r.tier_at_request for r in rows if r.tier_at_request)
    tier_distribution = [
        TierDistributionEntry(tier=k, request_count=v, percent=round(v / total_requests * 100, 2) if total_requests else 0.0)
        for k, v in tier_counts.most_common()
    ]

    buckets: dict[str, list] = defaultdict(list)
    for r in rows:
        bucket_key = r.requested_at.replace(minute=0, second=0, microsecond=0).isoformat()
        buckets[bucket_key].append(r)
    time_series = [
        TimeSeriesPoint(
            timestamp=k.replace("+00:00", "Z") if k.endswith("+00:00") else k + "Z",
            requests=len(v),
            p95_latency_ms=round(_p([r.latency_ms for r in v if r.latency_ms], 95), 2),
            cache_hit_rate_percent=round(sum(1 for r in v if r.cache_hit) / len(v) * 100, 2) if v else 0.0,
        )
        for k, v in sorted(buckets.items())
    ]

    kpis = Kpis(
        total_requests=total_requests,
        cache_hit_rate_percent=round(cache_hits / total_requests * 100, 2) if total_requests else 0.0,
        average_latency_ms=round(statistics.mean(latencies), 2) if latencies else 0.0,
        p95_latency_ms=round(_p(latencies, 95), 2),
        p99_latency_ms=round(_p(latencies, 99), 2),
        estimated_cost_usd=round(total_cost, 6),
        estimated_savings_usd=estimated_savings,
        error_rate_percent=round(errors / total_requests * 100, 2) if total_requests else 0.0,
        active_models=active_model_count,
        total_tokens=total_tokens,
    )

    return AnalyticsMetricsResponse(
        window=window,
        from_=since.isoformat().replace("+00:00", "Z"),
        to=now.isoformat().replace("+00:00", "Z"),
        kpis=kpis,
        model_distribution=model_distribution,
        tier_distribution=tier_distribution,
        time_series=time_series,
    )


@router.post("/analytics/chat", response_model=AnalyticsChatResponse)
def analytics_chat(
    body: AnalyticsChatRequest,
    db: Session = Depends(get_db),
    _principal: JwtPrincipal = Depends(get_admin_or_readonly),
):
    """
    NL -> SQL -> execute (allowlisted) -> NL summary. For the POC this uses a small
    deterministic intent classifier (no live LLM call needed for demo determinism);
    every generated SQL statement is still passed through the mandatory allowlist
    validator (services/sql_allowlist.py) exactly as the production NL->SQL pipeline
    would, per API Contract §9 "Analytics SQL Allowlist".
    """
    start = time.monotonic()
    question = body.question.lower()
    session_id = body.session_id or str(uuid.uuid4())

    if "cost" in question and "model" in question:
        sql = "SELECT model_used, SUM(cost_usd) as total_cost_usd FROM requests GROUP BY model_used ORDER BY total_cost_usd DESC"
        intent = "cost_by_model"
    elif "token" in question:
        sql = "SELECT model_used, SUM(total_tokens) as total_tokens FROM requests GROUP BY model_used ORDER BY total_tokens DESC"
        intent = "tokens_by_model"
    elif "latency" in question:
        sql = "SELECT model_used, AVG(latency_ms) as avg_latency_ms FROM requests GROUP BY model_used ORDER BY avg_latency_ms ASC"
        intent = "latency_comparison"
    elif "cache" in question:
        sql = "SELECT model_used, COUNT(*) as cache_hits FROM requests WHERE cache_hit = 1 GROUP BY model_used ORDER BY cache_hits DESC"
        intent = "cache_effectiveness"
    else:
        sql = "SELECT model_used, COUNT(*) as request_count FROM requests GROUP BY model_used ORDER BY request_count DESC"
        intent = "request_volume"

    try:
        validated_sql = validate_sql(sql)
    except SqlValidationError as exc:
        raise GatewayError(422, "validation_error", str(exc)) from exc

    from sqlalchemy import text

    result_rows = db.execute(text(validated_sql)).mappings().all()
    data = [dict(r) for r in result_rows]

    if not data:
        answer = "No data is available yet for that question. Send a few chat completion requests first."
    else:
        top = data[0]
        answer = f"Top result: {top}"

    latency_ms = int((time.monotonic() - start) * 1000)

    chart = None
    if data:
        keys = list(data[0].keys())
        chart = ChartSpec(type="bar", x_axis=keys[0], y_axis=keys[1] if len(keys) > 1 else keys[0], title=intent.replace("_", " ").title())

    return AnalyticsChatResponse(
        session_id=session_id, answer=answer, sql_used=validated_sql, data=data,
        chart=chart, query_intent=intent, confidence=0.85, latency_ms=latency_ms,
    )


@router.get("/analytics/export")
def analytics_export(
    format: str = Query(default="csv"),
    window: str = Query(default="24h"),
    model: str | None = Query(default=None),
    provider: str | None = Query(default=None),
    tier: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _principal: JwtPrincipal = Depends(get_admin_or_readonly),
):
    if format not in ("csv", "pdf"):
        raise GatewayError(400, "invalid_request", "format must be 'csv' or 'pdf'")
    if format == "pdf":
        raise GatewayError(400, "invalid_request", "pdf export is not implemented in this POC; use csv")

    _, rows = _filtered_rows(db, window, model, provider, tier)
    if not rows:
        raise GatewayError(422, "validation_error", "Time window produces no data")

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([
        "timestamp", "total_requests", "cache_hit_rate_percent", "p95_latency_ms",
        "cost_usd", "error_rate_percent", "model_used", "provider_used", "tier",
    ])
    for r in rows:
        writer.writerow([
            r.requested_at.isoformat(), 1, 100.0 if r.cache_hit else 0.0, r.latency_ms or 0,
            float(r.cost_usd or 0), 0.0 if r.status == "success" else 100.0,
            r.model_used, r.provider_used, r.tier_at_request,
        ])
    buffer.seek(0)

    filename = f"llm-gateway-metrics-{window}-{datetime.now(timezone.utc).date()}.csv"
    return StreamingResponse(
        iter([buffer.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
