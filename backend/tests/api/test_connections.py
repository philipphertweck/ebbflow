from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from ebbflow.models.banking import Connection


def test_list_connectors(fake_client: TestClient) -> None:
    r = fake_client.get("/api/connectors")
    assert r.status_code == 200
    assert r.json() == [
        {
            "id": "fake",
            "name": "Fake",
            "fields": [
                {"name": "login", "label": "Login", "type": "text", "secret": False},
                {"name": "pin", "label": "PIN", "type": "password", "secret": True},
            ],
        }
    ]


def test_create_connection_201(fake_client: TestClient) -> None:
    r = fake_client.post(
        "/api/connections",
        json={"connector_id": "fake", "label": "Main", "fields": {"login": "user1"}},
    )
    assert r.status_code == 201
    body = r.json()
    assert body["connector_id"] == "fake"
    assert body["fields"] == {"login": "user1"}
    assert body["last_run"] is None
    assert fake_client.get("/api/connections").json() == [body]


def test_create_connection_unknown_connector_422(fake_client: TestClient) -> None:
    r = fake_client.post(
        "/api/connections", json={"connector_id": "nope", "label": "x", "fields": {}}
    )
    assert r.status_code == 422


def test_create_connection_missing_field_422(fake_client: TestClient) -> None:
    r = fake_client.post(
        "/api/connections", json={"connector_id": "fake", "label": "x", "fields": {}}
    )
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["body", "fields", "login"]


def test_create_connection_rejects_secret_field_422(fake_client: TestClient) -> None:
    r = fake_client.post(
        "/api/connections",
        json={
            "connector_id": "fake",
            "label": "x",
            "fields": {"login": "u", "pin": "4711pin"},
        },
    )
    assert r.status_code == 422
    assert "4711pin" not in r.text


def test_client_shares_rolled_back_session(
    fake_client: TestClient, db_session: Session, migrated_engine: Engine
) -> None:
    r = fake_client.post(
        "/api/connections",
        json={"connector_id": "fake", "label": "Shared", "fields": {"login": "u"}},
    )
    assert r.status_code == 201
    assert db_session.scalars(select(Connection.label)).all() == ["Shared"]
    # Not committed: a separate connection outside the fixture's transaction sees nothing.
    with migrated_engine.connect() as other:
        assert other.execute(text("SELECT count(*) FROM connection")).scalar_one() == 0
