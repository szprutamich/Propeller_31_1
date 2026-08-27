"""Integration tests: GET/PUT /v1/models (API Contract Sec 10) -- JWT admin/read-only auth."""


def test_list_models_requires_jwt(client, seeded_models):
    resp = client.get("/v1/models")
    assert resp.status_code == 401


def test_readonly_can_list_models(client, seeded_models, readonly_token):
    resp = client.get("/v1/models", headers={"Authorization": f"Bearer {readonly_token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 3
    model_ids = {m["model_id"] for m in body["models"]}
    assert model_ids == {"fast-cheap", "balanced", "accurate-expensive"}
    # Cost fields must be present per NFR contract
    for m in body["models"]:
        assert "cost_per_1k_input_tokens_usd" in m
        assert "nfr_scores" in m


def test_readonly_cannot_update_model(client, seeded_models, readonly_token):
    resp = client.put(
        "/v1/models/fast-cheap",
        json={"status": "inactive"},
        headers={"Authorization": f"Bearer {readonly_token}"},
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "forbidden"


def test_admin_can_update_model_status(client, seeded_models, admin_token):
    resp = client.put(
        "/v1/models/fast-cheap",
        json={"status": "inactive"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "inactive"


def test_admin_can_update_cost_and_nfr_scores(client, seeded_models, admin_token):
    resp = client.put(
        "/v1/models/balanced",
        json={
            "cost_per_1k_input_tokens_usd": 0.0009,
            "nfr_scores": {"latency": 0.5, "cost": 0.5, "accuracy": 0.7},
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["cost_per_1k_input_tokens_usd"] == 0.0009
    assert body["nfr_scores"]["accuracy"] == 0.7


def test_update_nonexistent_model_returns_404(client, admin_token):
    resp = client.put(
        "/v1/models/does-not-exist",
        json={"status": "inactive"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 404
