"""
POST /v1/chat/completions and GET /v1/queue/{queue_id}/status
(docs/LLM_Gateway_API_Contract_V1.0.md §5-6).
"""
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_gateway_user
from app.core.config import settings
from app.db.session import get_db
from app.models.request_log import RequestLog
from app.models.user import User
from app.repositories.request_repository import RequestRepository
from app.schemas.chat import ChatCompletionRequest, QueuedResponse, QueueStatusResponse
from app.schemas.common import GatewayError
from app.services import gateway_service, rate_limiter
from app.services.nfr_parser import parse_nfr_headers
from app.services.providers.openrouter_client import build_provider
from app.services.queue_service import queue_manager

router = APIRouter()

_provider = build_provider()


async def _queue_processor(payload: dict) -> dict:
    """Runs the same pipeline used for the synchronous path, from a queued job (ADR-003)."""
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        nfr = parse_nfr_headers(payload["nfr_headers"])
        req = ChatCompletionRequest(**payload["body"])
        result = await gateway_service.run_completion_pipeline(
            db=db,
            provider=_provider,
            user_id=payload["user_id"],
            api_key_prefix=payload["api_key_prefix"],
            tier=payload["tier"],
            messages=[m.model_dump() for m in req.messages],
            temperature=req.temperature,
            max_tokens=req.max_tokens,
            top_p=req.top_p,
            nfr=nfr,
        )
        return gateway_service.to_response_dict(result)
    finally:
        db.close()


queue_manager.set_processor(_queue_processor)


@router.post("/chat/completions")
async def create_chat_completion(
    body: ChatCompletionRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_gateway_user),
    x_nfr_latency: str | None = Header(default=None, alias="X-NFR-Latency"),
    x_nfr_cost: str | None = Header(default=None, alias="X-NFR-Cost"),
    x_nfr_accuracy: str | None = Header(default=None, alias="X-NFR-Accuracy"),
    x_model_preference: str | None = Header(default=None, alias="X-Model-Preference"),
    x_context_window: str | None = Header(default=None, alias="X-Context-Window"),
    x_stream_required: str | None = Header(default=None, alias="X-Stream-Required"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    nfr = parse_nfr_headers({
        "x-nfr-latency": x_nfr_latency or "medium",
        "x-nfr-cost": x_nfr_cost or "medium",
        "x-nfr-accuracy": x_nfr_accuracy or "standard",
        "x-model-preference": x_model_preference,
        "x-context-window": x_context_window,
        "x-stream-required": x_stream_required,
    })

    allowed, remaining, reset_at = rate_limiter.check_and_consume(user.user_id, user.tier)
    limit = rate_limiter.get_limit(user.tier)
    response.headers["X-RateLimit-Limit"] = str(limit)
    response.headers["X-RateLimit-Remaining"] = str(remaining)
    response.headers["X-RateLimit-Reset"] = str(reset_at)
    response.headers["X-Request-Id"] = request.headers.get("X-Request-Id", "")

    if not allowed:
        payload = {
            "nfr_headers": {
                "x-nfr-latency": nfr.latency, "x-nfr-cost": nfr.cost, "x-nfr-accuracy": nfr.accuracy,
                "x-model-preference": nfr.model_preference, "x-context-window": nfr.context_window,
            },
            "body": body.model_dump(),
            "user_id": user.user_id,
            "api_key_prefix": user.api_key_prefix,
            "tier": user.tier,
        }
        job = queue_manager.enqueue(user.tier, payload, idempotency_key)
        now = datetime.now(timezone.utc)
        response.status_code = 202
        return QueuedResponse(
            queue_id=job.queue_id,
            status_url=f"/v1/queue/{job.queue_id}/status",
            retry_after_seconds=2.0,
            position_estimate=queue_manager.queue_depth(user.tier),
            tier=user.tier,
            enqueued_at=now.isoformat().replace("+00:00", "Z"),
            expires_at=(now + timedelta(seconds=settings.QUEUE_JOB_TTL_SECONDS)).isoformat().replace("+00:00", "Z"),
            request_id=job.queue_id,
        )

    result = await gateway_service.run_completion_pipeline(
        db=db,
        provider=_provider,
        user_id=user.user_id,
        api_key_prefix=user.api_key_prefix,
        tier=user.tier,
        messages=[m.model_dump() for m in body.messages],
        temperature=body.temperature,
        max_tokens=body.max_tokens,
        top_p=body.top_p,
        nfr=nfr,
    )
    return gateway_service.to_response_dict(result)


@router.get("/queue/{queue_id}/status")
async def get_queue_status(
    queue_id: str,
    user: User = Depends(get_current_gateway_user),
):
    record = queue_manager.get_status(queue_id)
    if record is None:
        raise GatewayError(404, "not_found", f"queue_id '{queue_id}' does not exist")
    if record.get("payload", {}).get("user_id") not in (None, user.user_id):
        raise GatewayError(401, "invalid_api_key", "This API key did not submit this queued request")

    def _iso(ts: float | None) -> str | None:
        if ts is None:
            return None
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat().replace("+00:00", "Z")

    return QueueStatusResponse(
        queue_id=record["queue_id"],
        status=record["status"],
        tier=record["tier"],
        enqueued_at=_iso(record["enqueued_at"]),
        expires_at=_iso(record["expires_at"]),
        processing_started_at=_iso(record.get("processing_started_at")),
        completed_at=_iso(record.get("completed_at")),
        retry_count=record.get("retry_count", 0),
        result=record.get("result"),
        error=record.get("error"),
    )
