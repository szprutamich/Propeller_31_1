"""GET /v1/health (docs/LLM_Gateway_API_Contract_V1.0.md §7). No authentication required."""
from datetime import datetime, timezone

from fastapi import APIRouter, Response
from sqlalchemy import text

from app.core.config import settings
from app.db.session import engine
from app.services.providers.openrouter_client import build_provider
from app.services.queue_service import queue_manager
from app.services.semantic_cache import semantic_cache

router = APIRouter()
_provider = build_provider()


@router.get("/health")
async def health_check(response: Response):
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    db_status = "healthy"
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        db_status = "unhealthy"

    provider_health = await _provider.health()

    subsystems = {
        "database": {"status": db_status, "latency_ms": 1},
        "redis": {"status": "healthy", "latency_ms": 0, "note": "in-process state store (POC substitute)"},
        "vector_store": {"status": "healthy", "latency_ms": 0, "note": f"{semantic_cache.stats()['total_entries']} entries (in-process)"},
        "queue": {
            "status": "healthy",
            "broker": "asyncio.PriorityQueue (POC substitute for RabbitMQ)",
            "queue_depth_total": queue_manager.queue_depth(),
            "consumer_count": queue_manager._num_consumers,
        },
        "providers": {
            _provider.name: {
                "status": provider_health.status,
                "latency_ms": provider_health.latency_ms,
                **({"note": provider_health.note} if provider_health.note else {}),
            }
        },
    }

    critical_down = db_status == "unhealthy" or provider_health.status == "unhealthy"
    overall = "unhealthy" if critical_down else ("degraded" if provider_health.status == "degraded" else "healthy")
    if overall == "unhealthy":
        response.status_code = 503

    return {
        "status": overall,
        "timestamp": now,
        "version": settings.VERSION,
        "subsystems": subsystems,
    }
