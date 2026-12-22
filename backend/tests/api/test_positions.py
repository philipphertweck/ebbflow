from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from ebbflow.domain import AccountInfo, AccountKind, PositionRow
from ebbflow.models.banking import Connection
from ebbflow.sync.sink import DbSink


def row(isin: str, price: str | None, value: str | None, average: str = "10") -> PositionRow:
    return PositionRow(
        isin,
        f"Name {isin[-1]}",
        Decimal(2),
        Decimal(average),
        None if price is None else Decimal(price),
        None if value is None else Decimal(value),
    )


def depot(session: Session, rows: list[PositionRow], balance: str) -> DbSink:
    connection = Connection(connector_id="fake", label="t", fields={})
    session.add(connection)
    session.commit()
    sink = DbSink(session, connection.id)
    sink.account(AccountInfo("depot", "Depot", AccountKind.DEPOT, "EUR", True, False))
    sink.positions("depot", rows)
    sink.balance("depot", date.today(), Decimal(balance))
    return sink


def test_positions_with_totals(client: TestClient, db_session: Session) -> None:
    assert client.get("/api/positions").json() == {"accounts": []}
    depot(db_session, [row("XF0000000001", "8", "16"), row("XF0000000002", "15", "30")], "46")
    [account] = client.get("/api/positions").json()["accounts"]
    assert account["name"] == "Depot"
    assert [p["isin"] for p in account["positions"]] == ["XF0000000002", "XF0000000001"]
    loser = account["positions"][1]
    assert (loser["cost"], loser["gain"], loser["gain_percent"]) == ("20.00", "-4.00", "-20.00")
    totals = [account[k] for k in ("value", "cost", "gain", "gain_percent")]
    assert totals == ["46.00", "40.00", "6.00", "15.00"]


def test_positions_without_a_price(client: TestClient, db_session: Session) -> None:
    depot(db_session, [row("XF0000000001", "8", "16"), row("XF0000000002", None, None, "0")], "16")
    [account] = client.get("/api/positions").json()["accounts"]
    assert account["cost"] == "20.00"
    assert account["value"] is account["gain"] is account["gain_percent"] is None
    unpriced = account["positions"][1]
    assert unpriced["price"] is unpriced["value"] is unpriced["gain"] is None


def test_depot_counts_in_the_balance_but_not_in_the_forecast(
    client: TestClient, db_session: Session
) -> None:
    depot(db_session, [row("XF0000000001", "8", "16")], "16")
    balances = client.get("/api/overview/balances", params={"days": 7}).json()
    assert balances["points"][-1]["balance"] == "16.00"
    forecast = client.get("/api/forecast")
    assert forecast.status_code == 200 and forecast.json()["start_balance"] == "0.00"
