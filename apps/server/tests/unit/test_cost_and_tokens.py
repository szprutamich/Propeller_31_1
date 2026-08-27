"""
Unit tests: Cost & Token NFR instrumentation (app/services/providers/*.cost).

This is the primary "Cost and Token" NFR the demo focuses on -- cost must be
computed deterministically from actual prompt/completion tokens x the model's
registered per-1k-token pricing (model_registry.cost_per_1k_*_tokens).
"""
from app.services.providers.mock_provider import MockProvider
from app.services.providers.openrouter_client import OpenRouterProvider


def test_mock_provider_cost_zero_tokens_is_zero_cost():
    provider = MockProvider()
    assert provider.cost(0, 0, 0.002, 0.002) == 0.0


def test_mock_provider_cost_matches_manual_calculation():
    provider = MockProvider()
    # 500 prompt tokens @ $0.0002/1k + 200 completion tokens @ $0.0004/1k
    expected = round((500 / 1000) * 0.0002 + (200 / 1000) * 0.0004, 8)
    assert provider.cost(500, 200, 0.0002, 0.0004) == expected


def test_openrouter_provider_cost_matches_mock_formula():
    provider = OpenRouterProvider(api_key="x", base_url="https://example.test", timeout=5.0)
    mock = MockProvider()
    assert provider.cost(1000, 1000, 0.001, 0.002) == mock.cost(1000, 1000, 0.001, 0.002)


def test_cost_scales_linearly_with_tokens():
    provider = MockProvider()
    base = provider.cost(1000, 0, 0.001, 0.0)
    double = provider.cost(2000, 0, 0.001, 0.0)
    assert double == round(base * 2, 8)


async def test_mock_provider_reports_nonzero_token_usage():
    provider = MockProvider()
    result = await provider.complete(
        model_slug="mistralai/mistral-7b-instruct:free",
        messages=[{"role": "user", "content": "What is the capital of France?"}],
    )
    assert result.prompt_tokens > 0
    assert result.completion_tokens > 0
    assert result.total_tokens == result.prompt_tokens + result.completion_tokens


async def test_mock_provider_embedding_has_stable_dimension():
    provider = MockProvider()
    e1 = await provider.embed("hello world", "text-embedding-model")
    e2 = await provider.embed("hello world", "text-embedding-model")
    assert len(e1.vector) == len(e2.vector)
    assert e1.vector == e2.vector  # deterministic given identical input
