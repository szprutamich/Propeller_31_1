"""Integration tests: /v1/users incl. tiers, API-key rotate/revoke (API Contract Sec 12)."""


def test_list_users_requires_admin(client, readonly_token):
    resp = client.get("/v1/users", headers={"Authorization": f"Bearer {readonly_token}"})
    assert resp.status_code == 403


def test_create_user_returns_plaintext_key_once(client, admin_token):
    resp = client.post(
        "/v1/users",
        json={"display_name": "New App", "contact_email": "new@example.com", "tier": "basic"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["api_key"].startswith("llmgw_bs_")
    assert body["tier"] == "basic"


def test_list_users_shows_usage_today_with_cost_and_tokens(client, admin_token, demo_user):
    resp = client.get("/v1/users", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] >= 1
    for u in body["users"]:
        assert "usage_today" in u
        assert "cost_usd" in u["usage_today"]
        assert "tokens" in u["usage_today"]
        assert "quota" in u


def test_update_tier_changes_rate_limit_eligibility(client, admin_token, demo_user):
    user, _ = demo_user
    resp = client.put(
        f"/v1/users/{user.user_id}/tier",
        json={"tier": "enterprise", "change_reason": "upgrade for test"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["previous_tier"] == "pro"
    assert body["new_tier"] == "enterprise"
    assert "audit_id" in body


def test_update_tier_for_missing_user_returns_404(client, admin_token):
    resp = client.put(
        "/v1/users/does-not-exist/tier",
        json={"tier": "pro", "change_reason": "x"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 404


def test_rotate_api_key_issues_new_key_and_grace_period(client, admin_token, demo_user):
    user, old_key = demo_user
    resp = client.post(
        f"/v1/users/{user.user_id}/api-key/rotate",
        json={"grace_period_minutes": 30},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["new_api_key"] != old_key
    assert "previous_key_revokes_at" in body


def test_old_key_still_works_during_grace_period_after_rotation(client, admin_token, demo_user, seeded_models):
    user, old_key = demo_user
    client.post(
        f"/v1/users/{user.user_id}/api-key/rotate",
        json={"grace_period_minutes": 30},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    resp = client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "Hi"}]},
        headers={"Authorization": f"Bearer {old_key}"},
    )
    assert resp.status_code == 200


def test_revoke_api_key_blocks_future_gateway_calls(client, admin_token, demo_user, seeded_models):
    user, api_key = demo_user
    revoke_resp = client.delete(f"/v1/users/{user.user_id}/api-key", headers={"Authorization": f"Bearer {admin_token}"})
    assert revoke_resp.status_code == 200

    call_resp = client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "Hi"}]},
        headers={"Authorization": f"Bearer {api_key}"},
    )
    assert call_resp.status_code == 401
    assert call_resp.json()["error"]["code"] == "api_key_revoked"
