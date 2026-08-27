"""Integration tests: GET/PUT /v1/routing (+ history) (API Contract Sec 11)."""


def test_get_routing_defaults_without_prior_config(client, admin_token):
    resp = client.get("/v1/routing", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["similarity_threshold"] == 0.85
    assert set(body["scoring_weights"].keys()) == {"latency", "cost", "accuracy"}


def test_update_routing_requires_admin(client, readonly_token):
    payload = {
        "failover_chain": [{"level": 1, "description": "l1", "models": ["m1"]}],
        "nfr_mapping": [],
        "similarity_threshold": 0.9,
        "scoring_weights": {"latency": 0.3, "cost": 0.5, "accuracy": 0.2},
        "change_reason": "test",
    }
    resp = client.put("/v1/routing", json=payload, headers={"Authorization": f"Bearer {readonly_token}"})
    assert resp.status_code == 403


def test_update_routing_persists_new_active_version(client, admin_token):
    payload = {
        "failover_chain": [{"level": 1, "description": "l1", "models": ["m1"]}],
        "nfr_mapping": [
            {"nfr": {"latency": "low", "cost": "low", "accuracy": "standard"}, "primary": "fast-cheap", "fallbacks": ["balanced"]}
        ],
        "similarity_threshold": 0.9,
        "scoring_weights": {"latency": 0.5, "cost": 0.3, "accuracy": 0.2},
        "change_reason": "cost optimisation test",
    }
    resp = client.put("/v1/routing", json=payload, headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["updated"] is True
    assert "audit_id" in body

    get_resp = client.get("/v1/routing", headers={"Authorization": f"Bearer {admin_token}"})
    assert get_resp.json()["similarity_threshold"] == 0.9
    assert get_resp.json()["scoring_weights"]["latency"] == 0.5


def test_routing_history_lists_versions(client, admin_token):
    payload = {
        "failover_chain": [],
        "nfr_mapping": [],
        "similarity_threshold": 0.8,
        "scoring_weights": {"latency": 0.3, "cost": 0.4, "accuracy": 0.3},
        "change_reason": "v1",
    }
    client.put("/v1/routing", json=payload, headers={"Authorization": f"Bearer {admin_token}"})
    payload["change_reason"] = "v2"
    payload["similarity_threshold"] = 0.87
    client.put("/v1/routing", json=payload, headers={"Authorization": f"Bearer {admin_token}"})

    resp = client.get("/v1/routing/history", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    assert resp.json()["total"] >= 2
