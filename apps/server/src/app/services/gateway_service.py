"""
Gateway orchestration -- the heart of the "custom OpenRouter-like" Intelligent LLM Gateway.

Pipeline for POST /v1/chat/completions (API Contract §5), executed either synchronously
(request path) or from a queued job (queue_service consumer, ADR-003):

  1. Parse & validate NFR headers (nfr_parser).
  2. Embed prompt, semantic-cache lookup (semantic_cache) -> instant hit short-circuits
     the pipeline with cost_usd = 0 (this alone is a major cost/token NFR lever).
  3. Rank active models by weighted NFR score (model_selector) using the active
     routing_config's weights when present, else defaults.
  4. Execute with failover across the ranked chain, respecting circuit breakers and
     any live failure simulation (failover).
  5. Compute cost_usd from actual prompt/completion tokens x the winning model's
     registered per-1k-token pricing (provider.cost) -- this is the primary
     Cost & Token NFR instrumentation point.
  6. Persist a full `RequestLog` row (tokens, cost, latency, cache/failover metadata)
     and store the result in the semantic cache for future reuse.
"""
import logging
import time
import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from app.core.config import settings
from app.models.model_registry import ModelRegistry
from app.models.request_log import RequestLog
from app.repositories.model_repository import ModelRepository
from app.repositories.request_repository import RequestRepository
from app.repositories.routing_repository import RoutingRepository
from app.schemas.common import GatewayError
from app.services import model_selector
from app.services.failover import call_with_failover
from app.services.nfr_parser import NfrRequirements
from app.services.providers.base import Provider
from app.services.semantic_cache import semantic_cache

GATEWAY_UNAVAILABLE_MSG = "All providers in the failover chain returned errors"


@dataclass
class PipelineResult:
    request_id: str
    model: str
    provider: str
    content: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float
    cache_hit: bool
    similarity_score: float | None
    cache_age_seconds: int | None
    latency_ms: int
    gateway_overhead_ms: int
    failover_attempts: int
    failover_chain: list[dict]
    selected_reason: str
    finish_reason: str
    created_ts: int
    nfr_latency: str = "medium"
    nfr_cost: str = "medium"
    nfr_accuracy: str = "standard"


def _messages_to_prompt(messages: list[dict]) -> str:
    return "\n".join(f"{m['role']}: {m['content']}" for m in messages)


def _scoring_weights(db: Session) -> dict | None:
    active = RoutingRepository(db).get_active()
    return dict(active.scoring_weights) if active and active.scoring_weights else None


def _similarity_threshold(db: Session) -> float | None:
    active = RoutingRepository(db).get_active()
    return float(active.similarity_threshold) if active else None


async def run_completion_pipeline(
    db: Session,
    provider: Provider,
    user_id: str,
    api_key_prefix: str,
    tier: str,
    messages: list[dict],
    temperature: float,
    max_tokens: int,
    top_p: float,
    nfr: NfrRequirements,
    queue_id: str | None = None,
) -> PipelineResult:
    request_id = str(uuid.uuid4())
    pipeline_start = time.monotonic()

    logger.debug("[Gateway] ── pipeline start  request_id=%s user=%s tier=%s", request_id, user_id, tier)

    model_repo = ModelRepository(db)
    request_repo = RequestRepository(db)
    all_models = model_repo.list_all()
    if not all_models:
        logger.error("[Gateway] No models registered — aborting")
        raise GatewayError(503, "service_unavailable", "No models are registered in the gateway")

    prompt_text = _messages_to_prompt(messages)

    threshold_override = _similarity_threshold(db)
    if threshold_override is not None:
        semantic_cache.set_threshold(threshold_override)

    embedding = None
    try:
        logger.debug("[Gateway] embedding prompt via %s", settings.OPENROUTER_EMBEDDING_MODEL)
        embedding = await provider.embed(prompt_text, settings.OPENROUTER_EMBEDDING_MODEL)
        cache_result = semantic_cache.lookup(prompt_text, embedding.vector)
        logger.debug(
            "[Gateway] cache lookup → hit=%s similarity=%s",
            cache_result.hit if cache_result else False,
            f"{cache_result.similarity_score:.4f}" if cache_result and cache_result.similarity_score else "n/a",
        )
    except Exception as _emb_exc:  # noqa: BLE001 -- embedding failure must never break the request
        logger.warning("[Gateway] embedding/cache step failed (non-fatal): %s", _emb_exc)
        cache_result = None

    if cache_result and cache_result.hit:
        entry = cache_result.entry
        latency_ms = int((time.monotonic() - pipeline_start) * 1000)
        result = PipelineResult(
            request_id=request_id,
            model=entry.model_used,
            provider=entry.provider_used,
            content=entry.response_payload.get("content", ""),
            prompt_tokens=entry.prompt_tokens,
            completion_tokens=entry.completion_tokens,
            total_tokens=entry.prompt_tokens + entry.completion_tokens,
            cost_usd=0.0,
            cache_hit=True,
            similarity_score=cache_result.similarity_score,
            cache_age_seconds=cache_result.cache_age_seconds,
            latency_ms=latency_ms,
            gateway_overhead_ms=latency_ms,
            failover_attempts=0,
            failover_chain=[],
            selected_reason="semantic_cache_hit",
            finish_reason="stop",
            created_ts=int(time.time()),
            nfr_latency=nfr.latency,
            nfr_cost=nfr.cost,
            nfr_accuracy=nfr.accuracy,
        )
        _persist_log(request_repo, result, request_id, user_id, api_key_prefix, tier, nfr, queue_id)
        return result

    weights = _scoring_weights(db)
    try:
        ranked = model_selector.rank_models(all_models, nfr, weights)
    except ValueError as exc:
        logger.error("[Gateway] model ranking failed: %s", exc)
        raise GatewayError(503, "service_unavailable", str(exc)) from exc
    if not ranked:
        logger.error("[Gateway] model ranking returned empty list — no active models")
        raise GatewayError(503, "service_unavailable", "No active models available for selection")
    logger.debug(
        "[Gateway] ranked %d model(s): %s",
        len(ranked),
        [(m.model_id, m.provider) for m in ranked],
    )

    _, selected_reason = model_selector.select_model(all_models, nfr, weights)

    provider_call_start = time.monotonic()
    logger.debug("[Gateway] starting failover call with %d candidate(s)", len(ranked))
    outcome = await call_with_failover(
        provider=provider,
        ranked_models=ranked,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        top_p=top_p,
    )
    provider_call_ms = int((time.monotonic() - provider_call_start) * 1000)
    logger.debug(
        "[Gateway] failover done — success=%s attempts=%d chain=%s latency=%dms",
        outcome.result is not None,
        outcome.attempts,
        [(a.model, a.failure_reason or "ok") for a in outcome.chain],
        provider_call_ms,
    )

    if outcome.result is None:
        any_timeout = any(a.failure_reason and "timeout" in a.failure_reason for a in outcome.chain)
        code = "provider_timeout" if any_timeout else "provider_error"
        status = 504 if any_timeout else 502
        logger.error(
            "[Gateway] all providers failed → %d %s | chain: %s",
            status,
            code,
            [(a.model, a.provider, a.failure_reason) for a in outcome.chain],
        )
        raise GatewayError(status, code, GATEWAY_UNAVAILABLE_MSG, {
            "failed_providers": [a.provider for a in outcome.chain],
        })

    chosen_model: ModelRegistry = next(m for m in ranked if m.model_id == outcome.chosen_model_id)
    cost_usd = provider.cost(
        outcome.result.prompt_tokens,
        outcome.result.completion_tokens,
        float(chosen_model.cost_per_1k_input_tokens),
        float(chosen_model.cost_per_1k_output_tokens),
    )

    total_latency_ms = int((time.monotonic() - pipeline_start) * 1000)
    gateway_overhead_ms = max(0, total_latency_ms - provider_call_ms)

    result = PipelineResult(
        request_id=request_id,
        model=chosen_model.model_id,
        provider=chosen_model.provider,
        content=outcome.result.content,
        prompt_tokens=outcome.result.prompt_tokens,
        completion_tokens=outcome.result.completion_tokens,
        total_tokens=outcome.result.total_tokens,
        cost_usd=cost_usd,
        cache_hit=False,
        similarity_score=None,
        cache_age_seconds=None,
        latency_ms=total_latency_ms,
        gateway_overhead_ms=gateway_overhead_ms,
        failover_attempts=outcome.attempts,
        failover_chain=[a.__dict__ for a in outcome.chain],
        selected_reason=selected_reason if outcome.attempts == 0 else (
            "failover simulate"
            if any(a.failure_reason and a.failure_reason.startswith("simulated_") for a in outcome.chain)
            else "failover"
        ),
        finish_reason=outcome.result.finish_reason,
        created_ts=int(time.time()),
        nfr_latency=nfr.latency,
        nfr_cost=nfr.cost,
        nfr_accuracy=nfr.accuracy,
    )

    try:
        if embedding is not None:
            semantic_cache.store(
                prompt=prompt_text,
                vector=embedding.vector,
                model_used=result.model,
                provider_used=result.provider,
                prompt_tokens=result.prompt_tokens,
                completion_tokens=result.completion_tokens,
                cost_usd=result.cost_usd,
                response_payload={"content": result.content},
            )
    except Exception:  # noqa: BLE001
        pass

    _persist_log(request_repo, result, request_id, user_id, api_key_prefix, tier, nfr, queue_id)
    return result


def _persist_log(
    request_repo: RequestRepository,
    result: PipelineResult,
    request_id: str,
    user_id: str,
    api_key_prefix: str,
    tier: str,
    nfr: NfrRequirements,
    queue_id: str | None,
) -> None:
    from datetime import datetime, timezone

    record = RequestLog(
        request_id=request_id,
        user_id=user_id,
        api_key_prefix=api_key_prefix,
        completed_at=datetime.now(timezone.utc),
        status="success",
        model_used=result.model,
        provider_used=result.provider,
        nfr_latency=nfr.latency,
        nfr_cost=nfr.cost,
        nfr_accuracy=nfr.accuracy,
        selected_reason=result.selected_reason,
        cache_hit=result.cache_hit,
        similarity_score=result.similarity_score,
        cache_age_seconds=result.cache_age_seconds,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        total_tokens=result.total_tokens,
        cost_usd=result.cost_usd,
        latency_ms=result.latency_ms,
        gateway_overhead_ms=result.gateway_overhead_ms,
        failover_attempts=result.failover_attempts,
        failover_chain=result.failover_chain,
        queue_id=queue_id,
        tier_at_request=tier,
    )
    request_repo.save(record)


def to_response_dict(result: PipelineResult) -> dict:
    return {
        "id": f"chatcmpl-{result.request_id}",
        "object": "chat.completion",
        "created": result.created_ts,
        "model": result.model,
        "provider": result.provider,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": result.content},
                "finish_reason": result.finish_reason,
            }
        ],
        "usage": {
            "prompt_tokens": result.prompt_tokens,
            "completion_tokens": result.completion_tokens,
            "total_tokens": result.total_tokens,
        },
        "metadata": {
            "cache_hit": result.cache_hit,
            "similarity_score": result.similarity_score,
            "cache_age_seconds": result.cache_age_seconds,
            "latency_ms": result.latency_ms,
            "gateway_overhead_ms": result.gateway_overhead_ms,
            "cost_usd": result.cost_usd,
            "failover_attempts": result.failover_attempts,
            "failover_chain": result.failover_chain,
            "selected_model": result.model,
            "selected_provider": result.provider,
            "selected_reason": result.selected_reason,
            "nfr_latency": result.nfr_latency,
            "nfr_cost": result.nfr_cost,
            "nfr_accuracy": result.nfr_accuracy,
            "request_id": result.request_id,
            "queue_id": None,
        },
    }
