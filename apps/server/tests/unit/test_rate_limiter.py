"""
Unit tests: tier-based rate limiting / throttling (app/services/rate_limiter.py).
Scalability NFR -- protects the gateway and downstream providers from a single
tenant monopolising throughput; also drives the queueing (202 Accepted) path.
"""
import time

from app.services import rate_limiter


def test_free_tier_limit_is_10_per_minute():
    assert rate_limiter.get_limit("free") == 10


def test_unknown_tier_falls_back_to_free_limit():
    assert rate_limiter.get_limit("nonexistent-tier") == rate_limiter.get_limit("free")


def test_allows_requests_up_to_limit_then_blocks():
    user_id = "user-rl-1"
    tier = "free"  # limit = 10/min
    allowed_count = 0
    for _ in range(10):
        allowed, _, _ = rate_limiter.check_and_consume(user_id, tier)
        if allowed:
            allowed_count += 1
    assert allowed_count == 10

    blocked, remaining, _ = rate_limiter.check_and_consume(user_id, tier)
    assert blocked is False
    assert remaining == 0


def test_higher_tier_gets_higher_throughput():
    for _ in range(10):
        rate_limiter.check_and_consume("user-rl-2", "free")
    allowed, _, _ = rate_limiter.check_and_consume("user-rl-2", "free")
    assert allowed is False

    # A different user on 'enterprise' tier is unaffected and has a much higher ceiling.
    allowed_enterprise, remaining_enterprise, _ = rate_limiter.check_and_consume("user-rl-3", "enterprise")
    assert allowed_enterprise is True
    assert remaining_enterprise > 100


def test_bucket_refills_after_window(monkeypatch):
    user_id = "user-rl-4"
    for _ in range(10):
        rate_limiter.check_and_consume(user_id, "free")
    blocked, _, _ = rate_limiter.check_and_consume(user_id, "free")
    assert blocked is False

    future = time.time() + 61
    monkeypatch.setattr(time, "time", lambda: future)
    allowed, remaining, _ = rate_limiter.check_and_consume(user_id, "free")
    assert allowed is True
    assert remaining == 9
