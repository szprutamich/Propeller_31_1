"""
Integration tests: POST/DELETE /v1/admin/simulate-failure, /v1/admin/queue/dlq*
(API Contract Sec 13/13a) -- verifies failover/reliability NFR demo tooling.
"""


def test_simulate_failure_requires_admin(client, readonly_token):
    resp = client.post(
        "/v1/admin/simulate-failure",
        json={"target_type": "model", "target": "fast-cheap", "failure_mode": "timeout", "duration_seconds": 30},
        headers={"Authorization": f"Bearer {readonly_token}"},
    )
    assert resp.status_code == 403


def test_simulate_failure_forces_failover_to_next_model(client, admin_token, demo_user, seeded_models):
    _, api_key = demo_user
    sim_resp = client.post(
        "/v1/admin/simulate-failure",
        json={"target_type": "model", "target": "fast-cheap", "failure_mode": "timeout", "duration_seconds": 60},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert sim_resp.status_code == 200
    simulation_id = sim_resp.json()["simulation_id"]

    try:
        chat_resp = client.post(
            "/v1/chat/completions",
            json={"messages": [{"role": "user", "content": "cheap task"}]},
            headers={"Authorization": f"Bearer {api_key}", "X-NFR-Cost": "low"},
        )
        assert chat_resp.status_code == 200
        body = chat_resp.json()
        assert body["metadata"]["selected_model"] != "fast-cheap"
        assert body["metadata"]["failover_attempts"] >= 1
    finally:
        client.delete(f"/v1/admin/simulate-failure/{simulation_id}", headers={"Authorization": f"Bearer {admin_token}"})


def test_cancel_unknown_simulation_returns_404(client, admin_token):
    resp = client.delete("/v1/admin/simulate-failure/does-not-exist", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 404


def test_list_dlq_empty_by_default(client, admin_token):
    resp = client.get("/v1/admin/queue/dlq", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    assert resp.json()["total"] == 0


def test_replay_unknown_dlq_entry_returns_404(client, admin_token):
    resp = client.post("/v1/admin/queue/replay/does-not-exist", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 404
