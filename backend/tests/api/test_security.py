import pytest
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


def test_same_site_other_port_rejected(fake_client: TestClient) -> None:
    r = fake_client.post(
        "/api/connections",
        json={"connector_id": "fake", "label": "x", "fields": {"login": "u"}},
        headers={"Origin": "http://localhost:5173", "Sec-Fetch-Site": "same-site"},
    )
    assert r.status_code == 403


def test_origin_null_rejected(fake_client: TestClient) -> None:
    r = fake_client.post("/api/connections", json={}, headers={"Origin": "null"})
    assert r.status_code == 403


def test_text_plain_post_rejected(fake_client: TestClient) -> None:
    r = fake_client.post("/api/connections", content="{}", headers={"Content-Type": "text/plain"})
    assert r.status_code == 415
    assert r.json() == {"detail": "Content-Type must be application/json"}


def test_json_with_charset_allowed(fake_client: TestClient) -> None:
    r = fake_client.post(
        "/api/connections",
        content='{"connector_id":"fake","label":"x","fields":{"login":"u"}}',
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    assert r.status_code == 201


def test_cross_origin_delete_rejected(fake_client: TestClient) -> None:
    r = fake_client.request(
        "DELETE", "/api/connections/1", json={}, headers={"Origin": "http://evil.example"}
    )
    assert r.status_code == 403


def test_delete_without_json_content_type_rejected(fake_client: TestClient) -> None:
    r = fake_client.request(
        "DELETE", "/api/connections/1", content="{}", headers={"Content-Type": "text/plain"}
    )
    assert r.status_code == 415


MUTATIONS = [
    ("POST", "/api/categories"),
    ("PATCH", "/api/categories/1"),
    ("DELETE", "/api/categories/1"),
    ("POST", "/api/category-rules"),
    ("DELETE", "/api/category-rules/1"),
    ("PUT", "/api/transactions/1/category"),
    ("PUT", "/api/recurring/dismissal"),
    ("POST", "/api/auth/setup"),
    ("POST", "/api/auth/login"),  # also login CSRF
    ("POST", "/api/auth/logout"),
    ("POST", "/api/auth/password"),
    ("POST", "/api/imports/preview"),
    ("POST", "/api/imports"),
    ("PUT", "/api/dashboard"),
]


@pytest.mark.parametrize("method,url", MUTATIONS)
def test_mutations_reject_cross_origin_and_non_json(
    client: TestClient, method: str, url: str
) -> None:
    r = client.request(method, url, json={}, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403
    r = client.request(method, url, content="{}", headers={"Content-Type": "text/plain"})
    assert r.status_code == 415
