"""
Integration tests: GET /v1/analytics/metrics, POST /v1/analytics/chat, GET /v1/analytics/export
(API Contract Sec 9) -- the aggregated Cost & Token NFR dashboard endpoint.
"""


def _chat(client, api_key, content="Hi", **headers):
    h = {"Authorization": f"Bearer {api_key}"}
    h.update(headers)
    return client.post("/v1/chat/completions", json={"messages": [{"role": "user", "content": content}]}, headers=h)


def test_metrics_requires_jwt(client):
    resp = client.get("/v1/analytics/metrics")
    assert resp.status_code == 401


def test_metrics_kpis_include_cost_and_tokens(client, admin_token, demo_user, seeded_models):
    _, api_key = demo_user
    _chat(client, api_key, "What is 2+2?")
    _chat(client, api_key, "What is the capital of Spain?")

    resp = client.get("/v1/analytics/metrics?window=24h", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["kpis"]["total_requests"] == 2
    assert body["kpis"]["total_tokens"] > 0
    assert body["kpis"]["estimated_cost_usd"] >= 0.0
    assert body["kpis"]["active_models"] == 3
    assert len(body["model_distribution"]) >= 1
    assert len(body["tier_distribution"]) >= 1


def test_metrics_filters_by_model(client, admin_token, demo_user, seeded_models):
    _, api_key = demo_user
    _chat(client, api_key, "Cheap task", **{"X-NFR-Cost": "low"})

    resp = client.get(
        "/v1/analytics/metrics?window=24h&model=fast-cheap", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert resp.status_code == 200
    assert resp.json()["kpis"]["total_requests"] == 1


def test_analytics_chat_returns_allowlisted_sql_and_data(client, admin_token, demo_user, seeded_models):
    _, api_key = demo_user
    _chat(client, api_key, "cost analysis", **{"X-NFR-Cost": "low"})

    resp = client.post(
        "/v1/analytics/chat",
        json={"question": "What is the total cost per model?"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["sql_used"].strip().upper().startswith("SELECT")
    assert "cost" in body["sql_used"].lower()
    assert body["query_intent"] == "cost_by_model"


def test_analytics_export_returns_csv(client, admin_token, demo_user, seeded_models):
    _, api_key = demo_user
    _chat(client, api_key, "export test")

    resp = client.get(
        "/v1/analytics/export?format=csv&window=24h", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]
    assert "cost_usd" in resp.text


def test_analytics_export_rejects_pdf(client, admin_token, demo_user, seeded_models):
    _, api_key = demo_user
    _chat(client, api_key, "export test 2")

    resp = client.get(
        "/v1/analytics/export?format=pdf&window=24h", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert resp.status_code == 400
