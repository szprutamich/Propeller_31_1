"""
Tier-based Rate Limiting / Throttling (Implementation Guide §2.1.4;
API Contract §14; DC-007 `ratelimit:{user_id}:*`).

Token bucket per API key, refilled continuously at `limit / 60` tokens/sec.
Tier limits per docs/LLM_Gateway_8Hour_Hackathon_Plan_V2.0.plan.md Sprint 2:
  free: 10/min, basic: 100/min, pro: 500/min, enterprise: 5000/min
"""
import time

from app.services.state_store import state_store

TIER_LIMITS_PER_MINUTE = {
    "free": 10,
    "basic": 100,
    "pro": 500,
    "enterprise": 5000,
}


def _bucket_key(user_id: str) -> str:
    return f"ratelimit:{user_id}:minute"


def get_limit(tier: str) -> int:
    return TIER_LIMITS_PER_MINUTE.get(tier, TIER_LIMITS_PER_MINUTE["free"])


def check_and_consume(user_id: str, tier: str) -> tuple[bool, int, int]:
    """
    Returns (allowed, remaining, reset_unix_ts).
    Token bucket: refill continuously based on elapsed time since last check.
    """
    limit = get_limit(tier)
    now = time.time()
    bucket = state_store.get(_bucket_key(user_id))

    if bucket is None:
        tokens = limit - 1
        window_start = now
        state_store.set(_bucket_key(user_id), {"tokens": tokens, "window_start": window_start}, ttl_seconds=90)
        reset_at = int(window_start + 60)
        return True, tokens, reset_at

    elapsed = now - bucket["window_start"]
    refill = elapsed * (limit / 60.0)
    tokens = min(limit, bucket["tokens"] + refill)

    if tokens < 1:
        reset_at = int(bucket["window_start"] + 60)
        state_store.set(_bucket_key(user_id), {"tokens": tokens, "window_start": bucket["window_start"]}, ttl_seconds=90)
        return False, 0, reset_at

    tokens -= 1
    window_start = bucket["window_start"] if elapsed < 60 else now
    if elapsed >= 60:
        tokens = limit - 1
    state_store.set(_bucket_key(user_id), {"tokens": tokens, "window_start": window_start}, ttl_seconds=90)
    reset_at = int(window_start + 60)
    return True, int(tokens), reset_at
