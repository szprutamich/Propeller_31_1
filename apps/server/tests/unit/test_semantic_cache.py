"""
Unit tests: semantic cache (app/services/semantic_cache.py).
This is the single biggest Cost & Token NFR lever -- a cache hit avoids an LLM
call entirely (cost_usd = 0, tokens billed = 0) while still returning a valid response.
"""
from app.services.semantic_cache import SemanticCache


def _vec(seed: float, dim: int = 8) -> list[float]:
    return [seed + i * 0.001 for i in range(dim)]


def test_miss_on_empty_cache():
    cache = SemanticCache(threshold=0.85)
    result = cache.lookup("hello world", _vec(0.1))
    assert result.hit is False
    stats = cache.stats()
    assert stats["total_entries"] == 0


def test_exact_prompt_hash_hit_costs_nothing():
    cache = SemanticCache(threshold=0.85)
    cache.store(
        prompt="What is the capital of France?",
        vector=_vec(0.5),
        model_used="mistral-small",
        provider_used="openrouter",
        prompt_tokens=6,
        completion_tokens=4,
        cost_usd=0.0001,
        response_payload={"content": "Paris"},
    )
    result = cache.lookup("What is the capital of France?", _vec(0.9))  # different vector, exact text match
    assert result.hit is True
    assert result.similarity_score == 1.0
    assert result.entry.response_payload["content"] == "Paris"


def test_normalisation_makes_whitespace_and_case_insensitive():
    cache = SemanticCache(threshold=0.85)
    cache.store(
        prompt="  What Is The Capital Of France?  ",
        vector=_vec(0.5),
        model_used="m", provider_used="p", prompt_tokens=1, completion_tokens=1,
        cost_usd=0.0, response_payload={"content": "Paris"},
    )
    result = cache.lookup("what is the capital of france?", _vec(0.1))
    assert result.hit is True


def test_similar_vector_above_threshold_is_a_hit():
    cache = SemanticCache(threshold=0.85)
    cache.store(
        prompt="prompt A", vector=_vec(0.5), model_used="m", provider_used="p",
        prompt_tokens=1, completion_tokens=1, cost_usd=0.0002, response_payload={"content": "resp"},
    )
    # Slightly different prompt text but a near-identical vector -> similarity hit, not exact-hash hit.
    result = cache.lookup("prompt B (rephrased)", _vec(0.5))
    assert result.hit is True
    assert result.similarity_score >= 0.85


def test_dissimilar_vector_below_threshold_is_a_miss():
    cache = SemanticCache(threshold=0.85)
    cache.store(
        prompt="prompt A", vector=[1.0, 0.0, 0.0, 0.0], model_used="m", provider_used="p",
        prompt_tokens=1, completion_tokens=1, cost_usd=0.0002, response_payload={"content": "resp"},
    )
    result = cache.lookup("totally different prompt", [0.0, 1.0, 0.0, 0.0])  # orthogonal vector
    assert result.hit is False


def test_stats_tracks_hits_misses_and_cost_savings():
    cache = SemanticCache(threshold=0.85)
    cache.store(
        prompt="prompt A", vector=_vec(0.5), model_used="m", provider_used="p",
        prompt_tokens=10, completion_tokens=10, cost_usd=0.01, response_payload={"content": "resp"},
    )
    cache.lookup("prompt A", _vec(0.5))  # hit
    # Miss vector must (a) match the stored vector's dimensionality (8, from
    # _vec()) for cosine similarity to be computable, and (b) actually point
    # in a dissimilar direction -- _vec(x) for any x is all-positive/
    # near-uniform, so two _vec(...) calls are always highly cosine-similar
    # regardless of magnitude. Use an alternating-sign vector of the same
    # dimension to get similarity well below the 0.85 threshold.
    cache.lookup("something else entirely", [9.0, -9.0, 3.0, -3.0, 1.0, -1.0, 5.0, -5.0])  # miss
    stats = cache.stats()
    assert stats["avoided_llm_calls"] == 1
    assert stats["estimated_cost_savings_usd"] == 0.01
    assert 0 < stats["hit_rate_percent"] < 100


def test_invalidate_all_clears_cache():
    cache = SemanticCache(threshold=0.85)
    cache.store(
        prompt="p1", vector=_vec(0.1), model_used="m", provider_used="p",
        prompt_tokens=1, completion_tokens=1, cost_usd=0.0, response_payload={},
    )
    count = cache.invalidate("all")
    assert count == 1
    assert cache.stats()["total_entries"] == 0


def test_lru_eviction_when_full():
    cache = SemanticCache(threshold=0.85, max_entries=2)
    cache.store(prompt="p1", vector=_vec(0.1), model_used="m", provider_used="p",
                prompt_tokens=1, completion_tokens=1, cost_usd=0.0, response_payload={})
    cache.store(prompt="p2", vector=_vec(0.2), model_used="m", provider_used="p",
                prompt_tokens=1, completion_tokens=1, cost_usd=0.0, response_payload={})
    cache.store(prompt="p3", vector=_vec(0.3), model_used="m", provider_used="p",
                prompt_tokens=1, completion_tokens=1, cost_usd=0.0, response_payload={})
    assert cache.stats()["total_entries"] == 2
