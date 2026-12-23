import threading
from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.models.banking import Connection, SyncRun
from ebbflow.sync.runtime import SyncRuntime
from tests.fakes import FakeConnector

Make = Callable[[FakeConnector], tuple[TestClient, SyncRuntime]]


def _conn(sf: sessionmaker[Session]) -> int:
    with sf() as s:
        c = Connection(connector_id="fake", label="t", fields={"login": "user1"})
        s.add(c)
        s.commit()
        return c.id


def test_start_sync_202_and_run_visible(
    make_sync_client: Make, committed_db: sessionmaker[Session]
) -> None:
    fake = FakeConnector()
    client, rt = make_sync_client(fake)
    cid = _conn(committed_db)
    r = client.post(f"/api/connections/{cid}/sync", json={"secrets": {"pin": "4711pin"}})
    assert r.status_code == 202
    run_id = r.json()["run_id"]
    rt.join(run_id, 5)
    run = client.get(f"/api/sync-runs/{run_id}").json()
    assert run["status"] == "done"
    assert run["connection_id"] == cid
    assert run["result"]["accounts"] == 2 and run["result"]["notes"] == []
    assert fake.credentials_seen == {"login": "user1", "pin": "4711pin"}


def test_start_sync_conflict_409(
    make_sync_client: Make, committed_db: sessionmaker[Session]
) -> None:
    gate = threading.Event()
    client, rt = make_sync_client(FakeConnector(approval_gate=gate))
    cid = _conn(committed_db)
    first = client.post(f"/api/connections/{cid}/sync", json={"secrets": {"pin": "1"}})
    assert first.status_code == 202
    r = client.post(f"/api/connections/{cid}/sync", json={"secrets": {"pin": "1"}})
    assert r.status_code == 409
    assert r.json() == {"detail": "A sync is already running"}
    gate.set()
    rt.join(first.json()["run_id"], 5)


def test_start_sync_unknown_connection_404(make_sync_client: Make) -> None:
    client, _ = make_sync_client(FakeConnector())
    r = client.post("/api/connections/999/sync", json={"secrets": {"pin": "1"}})
    assert r.status_code == 404


def test_start_sync_missing_secret_422(
    make_sync_client: Make, committed_db: sessionmaker[Session]
) -> None:
    client, _ = make_sync_client(FakeConnector())
    cid = _conn(committed_db)
    r = client.post(f"/api/connections/{cid}/sync", json={"secrets": {}})
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["body", "secrets", "pin"]


def test_start_sync_extra_secret_422(
    make_sync_client: Make, committed_db: sessionmaker[Session]
) -> None:
    client, _ = make_sync_client(FakeConnector())
    cid = _conn(committed_db)
    r = client.post(f"/api/connections/{cid}/sync", json={"secrets": {"pin": "1", "x": "2"}})
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["body", "secrets", "x"]


def test_validation_error_does_not_echo_input(
    make_sync_client: Make, committed_db: sessionmaker[Session]
) -> None:
    client, _ = make_sync_client(FakeConnector())
    cid = _conn(committed_db)
    for body in ({"secrets": "4711pin"}, {"secrets": {"pin": ["4711pin"]}}):
        r = client.post(f"/api/connections/{cid}/sync", json=body)
        assert r.status_code == 422
        assert "4711pin" not in r.text
        assert all(set(e) == {"loc", "msg", "type"} for e in r.json()["detail"])


def test_run_from_before_the_structured_result_stays_readable(
    make_sync_client: Make, committed_db: sessionmaker[Session]
) -> None:
    client, _ = make_sync_client(FakeConnector())
    cid = _conn(committed_db)
    with committed_db() as s:
        run = SyncRun(connection_id=cid, status="done", message="5 accounts, 1 new transaction")
        s.add(run)
        s.commit()
        run_id = run.id
    body = client.get(f"/api/sync-runs/{run_id}").json()
    assert (body["message"], body["result"]) == ("5 accounts, 1 new transaction", None)


def test_get_sync_run_404(make_sync_client: Make) -> None:
    client, _ = make_sync_client(FakeConnector())
    assert client.get("/api/sync-runs/999").status_code == 404


def test_answer_204_and_409(make_sync_client: Make, committed_db: sessionmaker[Session]) -> None:
    fake = FakeConnector(ask_question="Code?")
    client, rt = make_sync_client(fake)
    cid = _conn(committed_db)
    run_id = client.post(f"/api/connections/{cid}/sync", json={"secrets": {"pin": "1"}}).json()[
        "run_id"
    ]
    for _ in range(500):
        if client.get(f"/api/sync-runs/{run_id}").json()["status"] == "awaiting_input":
            break
        threading.Event().wait(0.01)
    r = client.post(f"/api/sync-runs/{run_id}/answer", json={"text": "123456"})
    assert r.status_code == 204
    rt.join(run_id, 5)
    assert fake.answer_received == "123456"
    assert client.post(f"/api/sync-runs/{run_id}/answer", json={"text": "x"}).status_code == 409


def test_connection_lists_live_last_run(
    make_sync_client: Make, committed_db: sessionmaker[Session]
) -> None:
    gate = threading.Event()
    client, rt = make_sync_client(FakeConnector(approval_gate=gate))
    cid = _conn(committed_db)
    run_id = client.post(f"/api/connections/{cid}/sync", json={"secrets": {"pin": "1"}}).json()[
        "run_id"
    ]
    last = client.get("/api/connections").json()[0]["last_run"]
    assert last["id"] == run_id
    assert last["status"] in ("running", "awaiting_approval")
    assert last["finished_at"] is None
    gate.set()
    rt.join(run_id, 5)
    assert client.get("/api/connections").json()[0]["last_run"]["status"] == "done"
