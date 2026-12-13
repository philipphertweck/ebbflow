from fastapi.testclient import TestClient


def test_untrusted_host_rejected(client: TestClient) -> None:
    assert client.get("/api/health", headers={"Host": "evil.example"}).status_code == 400


def test_cross_origin_post_rejected(fake_client: TestClient) -> None:
    r = fake_client.post(
        "/api/connections",
        json={"connector_id": "fake", "label": "x", "fields": {"login": "u"}},
        headers={"Origin": "http://evil.example"},
    )
    assert r.status_code == 403
    assert r.json() == {"detail": "Cross-origin request rejected"}


def test_sec_fetch_site_cross_site_rejected(fake_client: TestClient) -> None:
    r = fake_client.post("/api/connections", json={}, headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403


def test_same_origin_post_allowed(fake_client: TestClient) -> None:
    r = fake_client.post(
        "/api/connections",
        json={"connector_id": "fake", "label": "x", "fields": {"login": "u"}},
        headers={"Origin": "http://localhost:3000"},
    )
    assert r.status_code == 201
