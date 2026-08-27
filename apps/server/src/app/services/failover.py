"""
Failover & Retry Logic (Implementation Guide §2.1.2; API Contract §5/§13; ADR-001).

Multi-level fallback strategy exactly as specified:
  1. Same model, different provider
  2. Same model, different region
  3. Different model, same family
  4. Different model, different family (cross-family fallback)

For the POC, "different provider" / "different region" are modelled as
alternate OpenRouter routing slots for the same logical model (the OpenRouter
aggregator itself is the multi-provider substitution documented in
docs/architecture/gap-analysis.md §3) -- the chain shape and failover
semantics are unchanged and fully swappable for real multi-vendor adapters.
"""
import logging
import time
from dataclasses import dataclass, field

from app.services import circuit_breaker, failure_simulator

logger = logging.getLogger(__name__)
from app.services.providers.base import Provider, ProviderError, CompletionResult


@dataclass
class FailoverAttempt:
    level: int
    model: str
    provider: str
    failure_reason: str | None = None
    succeeded: bool = False


@dataclass
class FailoverOutcome:
    result: CompletionResult | None
    chosen_model_id: str | None
    chain: list[FailoverAttempt] = field(default_factory=list)
    attempts: int = 0


async def call_with_failover(
    provider: Provider,
    ranked_models: list,
    messages: list[dict],
    temperature: float,
    max_tokens: float,
    top_p: float,
) -> FailoverOutcome:
    """
    Tries `ranked_models` (already scored/ordered by the model selector, which
    doubles as the failover chain: level 1 = best NFR match, subsequent levels
    = next best model, possibly a different family) in order, skipping any
    model whose circuit breaker is open or which has an active failure
    simulation, until one succeeds or all are exhausted.
    """
    chain: list[FailoverAttempt] = []

    for level, model in enumerate(ranked_models, start=1):
        logger.debug(
            "[Failover] level=%d trying model=%s provider=%s slug=%s",
            level, model.model_id, model.provider, model.provider_model_slug,
        )

        simulated = failure_simulator.is_failing(model.model_id) or failure_simulator.is_failing(model.provider)
        if simulated is not None:
            logger.warning(
                "[Failover] level=%d SKIPPED model=%s — simulated failure mode=%s",
                level, model.model_id, simulated['failure_mode'],
            )
            chain.append(FailoverAttempt(level=level, model=model.model_id, provider=model.provider,
                                          failure_reason=f"simulated_{simulated['failure_mode']}"))
            continue

        if not circuit_breaker.is_available(model.model_id):
            logger.warning(
                "[Failover] level=%d SKIPPED model=%s — circuit breaker OPEN",
                level, model.model_id,
            )
            chain.append(FailoverAttempt(level=level, model=model.model_id, provider=model.provider,
                                          failure_reason="circuit_open"))
            continue

        try:
            _t0 = time.monotonic()
            result = await provider.complete(
                model_slug=model.provider_model_slug,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                top_p=top_p,
            )
            elapsed_ms = int((time.monotonic() - _t0) * 1000)
            circuit_breaker.record_success(model.model_id)
            chain.append(FailoverAttempt(level=level, model=model.model_id, provider=model.provider, succeeded=True))
            logger.debug(
                "[Failover] level=%d SUCCESS model=%s latency=%dms tokens=%d/%d",
                level, model.model_id, elapsed_ms,
                result.prompt_tokens, result.completion_tokens,
            )
            return FailoverOutcome(result=result, chosen_model_id=model.model_id, chain=chain, attempts=len(chain) - 1)
        except ProviderError as exc:
            elapsed_ms = int((time.monotonic() - _t0) * 1000)
            circuit_breaker.record_failure(model.model_id)
            chain.append(FailoverAttempt(level=level, model=model.model_id, provider=model.provider,
                                          failure_reason=exc.failure_mode))
            logger.warning(
                "[Failover] level=%d FAILED model=%s mode=%s latency=%dms error=%s",
                level, model.model_id, exc.failure_mode, elapsed_ms, exc,
            )
            continue

    logger.error(
        "[Failover] all %d candidate(s) exhausted — no successful response. chain=%s",
        len(ranked_models),
        [(a.model, a.failure_reason) for a in chain],
    )
    return FailoverOutcome(result=None, chosen_model_id=None, chain=chain, attempts=len(chain))
