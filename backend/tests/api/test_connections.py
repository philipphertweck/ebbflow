import threading
from collections.abc import Callable

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.models.banking import Connection, SyncRun
from ebbflow.sync.runtime import SyncRuntime
from tests.fakes import FakeConnector

Make = Callable[[FakeConnector], tuple[TestClient, SyncRuntime]]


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


def _delete(client: TestClient, connection_id: int) -> httpx.Response:
    # TestClient.delete() takes no json=; the cross-origin check needs a JSON content type.
    r: httpx.Response = client.request("DELETE", f"/api/connections/{connection_id}", json={})
    return r


def _make_conn(sf: sessionmaker[Session]) -> int:
    with sf() as s:
        c = Connection(connector_id="fake", label="t", fields={"login": "user1"})
        s.add(c)
        s.commit()
        return c.id


def test_delete_connection_204(make_sync_client: Make, committed_db: sessionmaker[Session]) -> None:
    client, rt = make_sync_client(FakeConnector())
    cid = _make_conn(committed_db)
    rt.join(rt.start(cid, {}), 5)
    assert client.get("/api/accounts").json() != []
    r = _delete(client, cid)
    assert r.status_code == 204
    assert r.content == b""
    assert client.get("/api/connections").json() == []
    assert client.get("/api/accounts").json() == []


def test_delete_never_synced_and_failed_connection_204(
    make_sync_client: Make, committed_db: sessionmaker[Session]
) -> None:
    client, _ = make_sync_client(FakeConnector())
    never = _make_conn(committed_db)
    failed = _make_conn(committed_db)
    with committed_db() as s:
        s.add(SyncRun(connection_id=failed, status="failed", error="boom"))
        s.commit()
    assert _delete(client, never).status_code == 204
    assert _delete(client, failed).status_code == 204
    assert client.get("/api/connections").json() == []


def test_delete_unknown_404(make_sync_client: Make) -> None:
    client, _ = make_sync_client(FakeConnector())
    r = _delete(client, 987654)
    assert r.status_code == 404
    assert r.json() == {"detail": "Unknown connection"}


def test_delete_live_sync_409(make_sync_client: Make, committed_db: sessionmaker[Session]) -> None:
    gate = threading.Event()
    client, rt = make_sync_client(FakeConnector(approval_gate=gate))
    cid = _make_conn(committed_db)
    run_id = rt.start(cid, {})
    try:
        r = _delete(client, cid)
        assert r.status_code == 409
        assert r.json() == {"detail": "A sync is running for this connection"}
        assert [c["id"] for c in client.get("/api/connections").json()] == [cid]
    finally:
        gate.set()
        rt.join(run_id, 5)
