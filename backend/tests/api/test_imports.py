import base64
import json
import threading
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.models.banking import Account, BalanceSnapshot, Connection, Transaction
from ebbflow.sync.runtime import SyncRuntime
from tests import csv_files as files
from tests.fakes import FakeConnector

Make = Callable[[FakeConnector], tuple[TestClient, SyncRuntime]]

SIMPLE = b"Datum;Betrag;Zweck\n01.06.2026;-1,00;a\n02.06.2026;-2,00;b\n"
ACCOUNT = {"label": "My CSV", "kind": "current", "currency": "EUR"}


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def preview(client: TestClient, data: bytes, **extra: Any) -> httpx.Response:
    r: httpx.Response = client.post("/api/imports/preview", json={"content": b64(data), **extra})
    return r


def run(client: TestClient, data: bytes, **extra: Any) -> httpx.Response:
    """Import with what the preview guesses, as the dialog does."""
    r: httpx.Response = preview(client, data, connection_id=extra.get("connection_id"))
    seen = (r if r.status_code == 200 else preview(client, data)).json()
    body = {
        "content": b64(data),
        "mapping": seen["mapping"],
        "date_format": seen["date_format"],
        "decimal": seen["decimal"] or ",",
        **extra,
    }
    if "connection_id" not in extra:
        body.setdefault("account", ACCOUNT)
    r = client.post("/api/imports", json=body)
    return r


def count(session: Session, model: type) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def test_preview_stores_nothing(client: TestClient, db_session: Session) -> None:
    rows = "".join(f"0{1 + i % 9}.06.2026;-1,00;r{i}\n" for i in range(12))
    r = preview(client, b"Datum;Betrag;Zweck\n" + rows.encode())
    assert r.status_code == 200
    body = r.json()
    assert body["columns"] == ["Datum", "Betrag", "Zweck"]
    assert body["mapping"]["date"] == "Datum"
    assert body["mapping"]["purpose"] == ["Zweck"]
    assert (body["date_format"], body["decimal"], body["decimal_ambiguous"]) == (
        "dd.mm.yyyy",
        ",",
        False,
    )
    assert (len(body["rows"]), body["total"], body["skipped"], body["errors"]) == (10, 12, 0, [])
    assert body["rows"][0]["amount"] == "-1.00"
    assert count(db_session, Connection) == 0


def test_preview_ambiguous_and_first_20_errors(client: TestClient) -> None:
    data = b"Datum;Betrag;Zweck\n01.06.2026;1.234;a\n"
    body = preview(client, data).json()
    assert (body["decimal"], body["decimal_ambiguous"], body["total"]) == (None, True, 1)
    assert preview(client, data, decimal=".").json()["errors"][0]["message"] == (
        "More than two decimals"
    )
    bad = b"Datum;Betrag;Zweck\n" + b"01.06.2026;x;a\n" * 30
    errors = preview(client, bad).json()["errors"]
    assert len(errors) == 20
    assert errors[0] == {"line": 2, "column": "Betrag", "message": "Unreadable amount"}


@pytest.mark.parametrize(
    "content,message",
    [
        ("not base64!", "base64"),
        ("ä", "base64"),
        (b64(b"nothing here"), "No header"),
        ("A" * 6_990_512, "at most"),
    ],
    ids=["garbage", "non-ascii", "no-header", "too-large"],
)
def test_unreadable_content_422(client: TestClient, content: str, message: str) -> None:
    r = client.post("/api/imports/preview", json={"content": content})
    assert r.status_code == 422
    assert message in r.json()["detail"][0]["msg"]
    assert len(r.text) < 500  # the file is not echoed


def test_import_creates_csv_account(client: TestClient, db_session: Session) -> None:
    r = run(client, files.GERMAN_GIRO, balance="1000.00", balance_date="2026-11-30")
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["new"], body["duplicates"], body["skipped"]) == (2, 0, 0)
    [conn] = client.get("/api/connections").json()
    assert (conn["id"], conn["connector_id"], conn["label"]) == (
        body["connection_id"],
        "csv",
        "My CSV",
    )
    assert json.loads(conn["fields"]["mapping"])["date"] == "Buchungstag"
    [account] = client.get("/api/accounts").json()
    assert account["id"] == body["account_id"]
    assert (account["name"], account["kind"], account["balance"], account["balance_date"]) == (
        "My CSV",
        "current",
        "1000.00",
        "2026-11-30",
    )
    assert account["transactions_available"] and account["balance_available"]
    assert db_session.scalars(select(Account.external_id)).all() == ["csv"]
    raw = db_session.scalars(select(Transaction.raw).order_by(Transaction.booking_date)).first()
    assert raw is not None and raw["Verwendungszweck"] == "Brötchen"


@pytest.mark.parametrize(
    "data",
    [
        files.GERMAN_GIRO,
        files.ENGLISH,
        files.DEBIT_CREDIT,
        files.BROKER,
        files.MULTILINE,
        files.FOOTER,
    ],
    ids=["giro", "english", "debit-credit", "broker", "multiline", "footer"],
)
def test_every_file_shape_imports_once(client: TestClient, data: bytes) -> None:
    first = run(client, data).json()
    assert first["new"] >= 2
    again = run(client, data, connection_id=first["connection_id"]).json()
    assert (again["new"], again["duplicates"]) == (0, first["new"])


def test_overlapping_files_and_identical_rows(client: TestClient, db_session: Session) -> None:
    head = b"Datum;Betrag;Zweck\n"
    twice = b"02.06.2026;-2,00;coffee\n" * 2
    first = run(client, head + b"01.06.2026;-1,00;a\n" + twice).json()
    assert (first["new"], first["duplicates"]) == (3, 0)
    later = head + twice + b"03.06.2026;-3,00;c\n"
    second = run(client, later, connection_id=first["connection_id"]).json()
    assert (second["new"], second["duplicates"]) == (1, 2)
    assert count(db_session, Transaction) == 4


@pytest.mark.parametrize("existing", [False, True])
def test_one_bad_row_stores_nothing(
    client: TestClient, db_session: Session, existing: bool
) -> None:
    extra: dict[str, Any] = {"balance": "5.00"}
    if existing:
        extra["connection_id"] = run(client, SIMPLE).json()["connection_id"]
    before = (count(db_session, Connection), count(db_session, Transaction))
    r = run(client, SIMPLE + b"03.06.2026;secret-cell;c\n", **extra)
    assert r.status_code == 422
    assert r.json()["detail"] == [
        {
            "loc": ["body", "content"],
            "msg": "Unreadable amount",
            "type": "value_error",
            "line": 4,
            "column": "Betrag",
        }
    ]
    assert "secret-cell" not in r.text
    assert (count(db_session, Connection), count(db_session, Transaction)) == before
    assert count(db_session, BalanceSnapshot) == 0


def test_currency_must_match_account(client: TestClient) -> None:
    data = b"Datum;Betrag;Currency\n01.06.2026;1;USD\n"
    assert run(client, data).status_code == 422
    r = run(client, data, account={**ACCOUNT, "currency": "USD"})
    assert r.status_code == 200
    again = preview(client, data, connection_id=r.json()["connection_id"]).json()
    assert again["errors"] == []


@pytest.mark.parametrize(
    "change",
    [
        {"mapping": {"date": "Datum"}},
        {"mapping": {"date": "Datum", "amount": "nope"}},
        {"mapping": {"date": "Datum", "debit": "Betrag"}},
        {"account": None},
        {"connection_id": 1},  # both targets
        {"account": {**ACCOUNT, "label": "  "}},
        {"account": {**ACCOUNT, "label": "a\u0000b"}},
        {"account": {**ACCOUNT, "currency": "euro"}},
        {"decimal": None},
        {"balance": "1.234"},
        {"balance": "1000000000000"},
        {"balance": "1", "balance_date": "2099-01-01"},
    ],
)
def test_invalid_request_422(
    client: TestClient, db_session: Session, change: dict[str, Any]
) -> None:
    r = run(client, SIMPLE, **{"account": ACCOUNT, **change})
    assert r.status_code == 422, r.text
    assert count(db_session, Connection) == 0


def test_balance_without_date_is_today(client: TestClient, db_session: Session) -> None:
    run(client, SIMPLE, balance="-12.30")
    snap = db_session.scalars(select(BalanceSnapshot)).one()
    assert (str(snap.balance), snap.date) == ("-12.30", _today())


def _today() -> Any:
    from ebbflow.api.deps import get_today

    return get_today()


def test_categories_are_assigned(client: TestClient, db_session: Session) -> None:
    run(client, b"Datum;Betrag;Empfaenger\n01.06.2026;-20,00;REWE Markt\n")
    tx = db_session.scalars(select(Transaction)).one()
    assert tx.category_id is not None and tx.category_source == "default"


def test_mapping_is_remembered(client: TestClient) -> None:
    data = b"Datum;Betrag;Zweck;Extra\n01.06.2026;-1,00;a;b\n"
    mapping = {"date": "Datum", "amount": "Betrag", "purpose": ["Extra"]}
    cid = run(client, data, mapping=mapping).json()["connection_id"]
    seen = preview(client, data, connection_id=cid).json()
    assert seen["mapping"]["purpose"] == ["Extra"]
    # a chosen mapping wins over the remembered one
    chosen = {**mapping, "purpose": ["Zweck"]}
    assert preview(client, data, connection_id=cid, mapping=chosen).json()["mapping"][
        "purpose"
    ] == ["Zweck"]
    # columns gone: guess again
    assert preview(client, SIMPLE, connection_id=cid).json()["mapping"]["purpose"] == ["Zweck"]


def test_user_name_and_kind_survive(client: TestClient) -> None:
    first = run(client, SIMPLE).json()
    client.patch(
        f"/api/accounts/{first['account_id']}", json={"display_name": "Mine", "kind": "savings"}
    )
    second = run(client, SIMPLE, connection_id=first["connection_id"]).json()
    assert second["account_id"] == first["account_id"]
    [account] = client.get("/api/accounts").json()
    assert (account["name"], account["bank_name"], account["kind"]) == ("Mine", "My CSV", "savings")


def test_only_csv_connections_take_imports(client: TestClient, db_session: Session) -> None:
    bank = Connection(connector_id="dkb", label="Bank", fields={})
    db_session.add(bank)
    db_session.commit()
    for cid in (bank.id, 987654):
        assert preview(client, SIMPLE, connection_id=cid).status_code == 404
        r = run(client, SIMPLE, connection_id=cid, mapping={"date": "Datum", "amount": "Betrag"},
                date_format="dd.mm.yyyy")  # fmt: skip
        assert r.status_code == 404
        assert r.json() == {"detail": "Unknown CSV account"}
    assert count(db_session, Transaction) == 0


def test_csv_is_not_a_connector(client: TestClient) -> None:
    assert "csv" not in [c["id"] for c in client.get("/api/connectors").json()]
    r = client.post("/api/connections", json={"connector_id": "csv", "label": "x", "fields": {}})
    assert r.status_code == 422


def test_sync_404_and_delete(make_sync_client: Make, committed_db: sessionmaker[Session]) -> None:
    client, _ = make_sync_client(FakeConnector())
    cid = run(client, SIMPLE).json()["connection_id"]
    r = client.post(f"/api/connections/{cid}/sync", json={"secrets": {}})
    assert r.status_code == 404
    assert client.request("DELETE", f"/api/connections/{cid}", json={}).status_code == 204
    with committed_db() as s:
        assert count(s, Transaction) == 0


@pytest.mark.parametrize("deleted", [True, False])
def test_import_waits_for_the_connection_lock(
    make_sync_client: Make, committed_db: sessionmaker[Session], deleted: bool
) -> None:
    """A deletion (or another writer) holding the row: the import waits for its outcome."""
    client, _ = make_sync_client(FakeConnector())
    cid = run(client, SIMPLE).json()["connection_id"]
    body = {
        "content": b64(SIMPLE + b"03.06.2026;-3,00;c\n"),
        "mapping": {"date": "Datum", "amount": "Betrag", "purpose": ["Zweck"]},
        "date_format": "dd.mm.yyyy",
        "decimal": ",",
        "connection_id": cid,
    }
    responses: list[httpx.Response] = []
    thread = threading.Thread(
        target=lambda: responses.append(client.post("/api/imports", json=body))
    )
    with committed_db() as other:
        if deleted:
            other.execute(delete(Connection).where(Connection.id == cid))
        else:
            other.scalars(select(Connection).where(Connection.id == cid).with_for_update()).one()
        thread.start()
        thread.join(0.5)
        assert thread.is_alive()
        other.commit()
    thread.join(10)
    [r] = responses
    if deleted:
        assert r.status_code == 404
    else:
        assert r.json()["new"] == 1
