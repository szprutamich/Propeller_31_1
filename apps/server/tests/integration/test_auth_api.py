"""Integration tests: POST /v1/auth/login (POC-only JWT issuance, see routes/auth.py docstring)."""


def test_login_with_valid_admin_credentials_issues_admin_jwt(client):
    resp = client.post("/v1/auth/login", json={"email": "admin@llmgateway.local", "password": "admin123"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["role"] == "admin"
    assert body["token_type"] == "bearer"
    assert len(body["access_token"].split(".")) == 3  # header.payload.signature


def test_login_with_valid_viewer_credentials_issues_readonly_jwt(client):
    resp = client.post("/v1/auth/login", json={"email": "viewer@llmgateway.local", "password": "viewer123"})
    assert resp.status_code == 200
    assert resp.json()["role"] == "read-only"


def test_login_with_wrong_password_returns_401(client):
    resp = client.post("/v1/auth/login", json={"email": "admin@llmgateway.local", "password": "wrong"})
    assert resp.status_code == 401


def test_issued_jwt_works_against_a_protected_endpoint(client, seeded_models):
    login_resp = client.post("/v1/auth/login", json={"email": "admin@llmgateway.local", "password": "admin123"})
    token = login_resp.json()["access_token"]
    resp = client.get("/v1/models", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
