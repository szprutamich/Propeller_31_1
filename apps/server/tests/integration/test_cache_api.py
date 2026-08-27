"""Integration tests: GET /v1/cache/stats, DELETE /v1/cache (API Contract Sec 8)."""


def test_cache_stats_requires_jwt(client):
    resp = client.get("/v1/cache/stats")
    assert resp.status_code == 401


def test_cache_stats_reflects_hits_after_repeated_prompt(client, admin_token, demo_user, seeded_models):
    _, api_key = demo_user
    prompt = {"messages": [{"role": "user", "content": "Repeat prompt for cache test"}]}
    client.post("/v1/chat/completions", json=prompt, headers={"Authorization": f"Bearer {api_key}"})
    client.post("/v1/chat/completions", json=prompt, headers={"Authorization": f"Bearer {api_key}"})

    resp = client.get("/v1/cache/stats", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["avoided_llm_calls"] >= 1
    assert body["estimated_cost_savings_usd"] >= 0.0


def test_invalidate_cache_requires_admin(client, readonly_token):
    resp = client.request(
        "DELETE", "/v1/cache", json={"invalidation_type": "all"},
        headers={"Authorization": f"Bearer {readonly_token}"},
    )
    assert resp.status_code == 403


def test_invalidate_all_clears_cache(client, admin_token, demo_user, seeded_models):
    _, api_key = demo_user
    prompt = {"messages": [{"role": "user", "content": "Cache clear test prompt"}]}
    client.post("/v1/chat/completions", json=prompt, headers={"Authorization": f"Bearer {api_key}"})

    resp = client.request(
        "DELETE", "/v1/cache", json={"invalidation_type": "all", "reason": "test cleanup"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["invalidated_count"] >= 1

    stats = client.get("/v1/cache/stats", headers={"Authorization": f"Bearer {admin_token}"})
    assert stats.json()["total_entries"] == 0
