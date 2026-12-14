from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.sync.runtime import SyncRuntime
from tests.fakes import FakeConnector


def test_list_accounts(client: TestClient, seeded: dict[str, int]) -> None:
    [a] = client.get("/api/accounts").json()
    assert a["name"] == "Girokonto"
    assert a["balance"] == "1234.50"  # latest snapshot, as a string
    assert a["balance_date"] == "2026-12-05"
    assert a["kind"] == "current"
    assert a["kind_set_by_user"] is False


def test_patch_display_name_and_blank_resets(client: TestClient, seeded: dict[str, int]) -> None:
    url = f"/api/accounts/{seeded['account']}"
    r = client.patch(url, json={"display_name": "  Daily  "})
    assert r.status_code == 200
    assert r.json()["display_name"] == "Daily"
    assert r.json()["name"] == "Daily"
    r = client.patch(url, json={"display_name": "   "})
    assert r.json()["display_name"] is None
    assert r.json()["name"] == "Girokonto"


def test_patch_display_name_too_long_422(client: TestClient, seeded: dict[str, int]) -> None:
    r = client.patch(f"/api/accounts/{seeded['account']}", json={"display_name": "x" * 101})
    assert r.status_code == 422


def test_patch_invalid_kind_422(client: TestClient, seeded: dict[str, int]) -> None:
    assert (
        client.patch(f"/api/accounts/{seeded['account']}", json={"kind": "bogus"}).status_code
        == 422
    )


def test_patch_unknown_account_404(client: TestClient) -> None:
    assert client.patch("/api/accounts/999", json={"kind": "savings"}).status_code == 404


def test_patch_kind_marks_user_set_and_survives_sync(
    make_sync_client: Callable[[FakeConnector], tuple[TestClient, SyncRuntime]],
    committed_db: sessionmaker[Session],
) -> None:
    from ebbflow.models.banking import Connection

    client, rt = make_sync_client(FakeConnector(accounts=1, rows_per_account=[0]))
    with committed_db() as s:
        c = Connection(connector_id="fake", label="t", fields={"login": "u"})
        s.add(c)
        s.commit()
        cid = c.id
    rt.join(
        client.post(f"/api/connections/{cid}/sync", json={"secrets": {"pin": "1"}}).json()[
            "run_id"
        ],
        5,
    )
    [a] = client.get("/api/accounts").json()
    assert a["kind"] == "current"
    r = client.patch(f"/api/accounts/{a['id']}", json={"kind": "savings"})
    assert r.json()["kind"] == "savings"
    assert r.json()["kind_set_by_user"] is True
    rt.join(
        client.post(f"/api/connections/{cid}/sync", json={"secrets": {"pin": "1"}}).json()[
            "run_id"
        ],
        5,
    )
    [a] = client.get("/api/accounts").json()
    assert a["kind"] == "savings"
    assert a["kind_set_by_user"] is True
