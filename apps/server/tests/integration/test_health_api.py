"""Integration tests: GET /v1/health (API Contract Sec 7) -- no auth required."""


def test_health_returns_200_without_auth(client):
    resp = client.get("/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "healthy"
    assert "database" in body["subsystems"]
    assert "queue" in body["subsystems"]


def test_legacy_health_probe_path(client):
    resp = client.get("/health")
    assert resp.status_code == 200
