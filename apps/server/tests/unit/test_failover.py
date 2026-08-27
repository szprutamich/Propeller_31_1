"""
Unit tests: multi-level failover chain (app/services/failover.py).
Reliability/Availability NFR -- verifies the gateway automatically falls
through the ranked model chain when a provider fails or is circuit-broken.
"""
from app.services import circuit_breaker, failure_simulator
from app.services.failover import call_with_failover
from app.services.providers.mock_provider import MockProvider


async def test_succeeds_on_first_model_with_zero_failover(seeded_models):
    provider = MockProvider()
    outcome = await call_with_failover(
        provider=provider, ranked_models=seeded_models[:1],
        messages=[{"role": "user", "content": "hi"}], temperature=0.7, max_tokens=100, top_p=1.0,
    )
    assert outcome.result is not None
    assert outcome.attempts == 0
    assert outcome.chosen_model_id == seeded_models[0].model_id
    assert outcome.chain[0].succeeded is True


async def test_skips_model_with_open_circuit_breaker(seeded_models):
    circuit_breaker.reset(seeded_models[0].model_id)
    for _ in range(10):
        circuit_breaker.record_failure(seeded_models[0].model_id)

    provider = MockProvider()
    outcome = await call_with_failover(
        provider=provider, ranked_models=seeded_models,
        messages=[{"role": "user", "content": "hi"}], temperature=0.7, max_tokens=100, top_p=1.0,
    )
    assert outcome.result is not None
    assert outcome.chosen_model_id == seeded_models[1].model_id
    assert outcome.chain[0].failure_reason == "circuit_open"
    assert outcome.chain[1].succeeded is True


async def test_skips_model_under_active_failure_simulation(seeded_models):
    record = failure_simulator.start_simulation(
        target_type="model", target=seeded_models[0].model_id, failure_mode="timeout", duration_seconds=30,
    )
    try:
        provider = MockProvider()
        outcome = await call_with_failover(
            provider=provider, ranked_models=seeded_models,
            messages=[{"role": "user", "content": "hi"}], temperature=0.7, max_tokens=100, top_p=1.0,
        )
        assert outcome.chosen_model_id == seeded_models[1].model_id
        assert "simulated_timeout" in outcome.chain[0].failure_reason
    finally:
        failure_simulator.cancel_simulation(record["simulation_id"])


async def test_all_models_exhausted_returns_none_result(seeded_models):
    for m in seeded_models:
        circuit_breaker.reset(m.model_id)
        for _ in range(10):
            circuit_breaker.record_failure(m.model_id)

    provider = MockProvider()
    outcome = await call_with_failover(
        provider=provider, ranked_models=seeded_models,
        messages=[{"role": "user", "content": "hi"}], temperature=0.7, max_tokens=100, top_p=1.0,
    )
    assert outcome.result is None
    assert outcome.attempts == len(seeded_models)
    assert all(a.failure_reason == "circuit_open" for a in outcome.chain)
