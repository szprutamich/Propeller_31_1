"""
Integration tests: POST /v1/chat/completions (API Contract Sec 5).

Exercises the full gateway pipeline end-to-end through the HTTP layer using
TestClient + the deterministic MockProvider (no external network calls),
with a focus on the Cost & Token NFR fields that must appear in every response.
"""


def _headers(api_key: str, **nfr_headers) -> dict:
    headers = {"Authorization": f"Bearer {api_key}"}
    headers.update(nfr_headers)
    return headers


def test_requires_authorization_header(client):
    resp = client.post("/v1/chat/completions", json={"messages": [{"role": "user", "content": "hi"}]})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "missing_credentials"


def test_rejects_invalid_api_key(client):
    resp = client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "hi"}]},
        headers=_headers("llmgw_fr_doesnotexist00000000000000"),
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "invalid_api_key"


def test_successful_completion_returns_cost_and_token_metadata(client, demo_user, seeded_models):
    _, api_key = demo_user
    resp = client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "What is the capital of France?"}]},
        headers=_headers(api_key),
    )
    assert resp.status_code == 200
    body = resp.json()

    # Token/cost NFR contract fields
    assert body["usage"]["prompt_tokens"] > 0
    assert body["usage"]["completion_tokens"] > 0
    assert body["usage"]["total_tokens"] == body["usage"]["prompt_tokens"] + body["usage"]["completion_tokens"]
    assert body["metadata"]["cost_usd"] >= 0.0
    assert isinstance(body["metadata"]["cost_usd"], float)

    # Routing/NFR contract fields
    assert body["metadata"]["selected_model"] in {m.model_id for m in seeded_models}
    assert body["metadata"]["selected_reason"] in {"nfr_weighted_score", "model_preference", "semantic_cache_hit"}
    assert body["metadata"]["cache_hit"] is False
    assert "request_id" in body["metadata"]


def test_cost_priority_header_routes_to_cheapest_model(client, demo_user, seeded_models):
    _, api_key = demo_user
    resp = client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "Summarise this in one word."}]},
        headers=_headers(api_key, **{"X-NFR-Cost": "low", "X-NFR-Latency": "medium", "X-NFR-Accuracy": "standard"}),
    )
    assert resp.status_code == 200
    assert resp.json()["metadata"]["selected_model"] == "fast-cheap"


def test_accuracy_priority_header_routes_to_most_capable_model(client, demo_user, seeded_models):
    # With fixed weights (latency 30% / cost 40% / accuracy 30%), a single
    # extreme dimension against two "medium" defaults isn't always enough to
    # flip the winner away from the "balanced" model -- this mirrors the
    # hackathon demo's exact "High Accuracy Request -> should select Gemma"
    # combination (X-NFR-Latency: high, X-NFR-Cost: high, X-NFR-Accuracy:
    # critical), see docs/LLM_Gateway_8Hour_Hackathon_Plan_V2.0.plan.md.
    _, api_key = demo_user
    resp = client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "Explain quantum entanglement rigorously."}]},
        headers=_headers(api_key, **{"X-NFR-Latency": "high", "X-NFR-Cost": "high", "X-NFR-Accuracy": "critical"}),
    )
    assert resp.status_code == 200
    assert resp.json()["metadata"]["selected_model"] == "accurate-expensive"


def test_model_preference_header_is_honoured(client, demo_user, seeded_models):
    _, api_key = demo_user
    resp = client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "Hi"}]},
        headers=_headers(api_key, **{"X-Model-Preference": "balanced"}),
    )
    assert resp.status_code == 200
    assert resp.json()["metadata"]["selected_model"] == "balanced"
    assert resp.json()["metadata"]["selected_reason"] == "model_preference"


def test_invalid_nfr_header_returns_400(client, demo_user, seeded_models):
    _, api_key = demo_user
    resp = client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "Hi"}]},
        headers=_headers(api_key, **{"X-NFR-Cost": "ultra-cheap"}),
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "invalid_nfr_header"


def test_repeated_identical_prompt_is_served_from_cache_second_time(client, demo_user, seeded_models):
    _, api_key = demo_user
    prompt = {"messages": [{"role": "user", "content": "What is the capital of Germany?"}]}

    first = client.post("/v1/chat/completions", json=prompt, headers=_headers(api_key))
    assert first.status_code == 200
    assert first.json()["metadata"]["cache_hit"] is False

    second = client.post("/v1/chat/completions", json=prompt, headers=_headers(api_key))
    assert second.status_code == 200
    assert second.json()["metadata"]["cache_hit"] is True
    assert second.json()["metadata"]["cost_usd"] == 0.0


def test_rate_limit_headers_present_on_every_response(client, demo_user, seeded_models):
    _, api_key = demo_user
    resp = client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "Hi"}]},
        headers=_headers(api_key),
    )
    assert "X-RateLimit-Limit" in resp.headers
    assert "X-RateLimit-Remaining" in resp.headers
    assert "X-RateLimit-Reset" in resp.headers


def test_free_tier_rate_limit_eventually_queues_request(client, db, seeded_models):
    """Free tier = 10 req/min; the 11th request within the window should be queued (202)."""
    from app.core.security import generate_api_key, hash_api_key, key_display_prefix
    from app.models.user import User

    plaintext_key = generate_api_key("free")
    user = User(
        display_name="Rate Limit Test User", contact_email="rl@example.com", tier="free",
        api_key_hash=hash_api_key(plaintext_key), api_key_prefix=key_display_prefix(plaintext_key),
    )
    db.add(user)
    db.commit()

    last_status = None
    for _ in range(11):
        resp = client.post(
            "/v1/chat/completions",
            json={"messages": [{"role": "user", "content": "Hi"}]},
            headers=_headers(plaintext_key),
        )
        last_status = resp.status_code
    assert last_status == 202
    queued_body = resp.json()
    assert "queue_id" in queued_body
    assert queued_body["tier"] == "free"
