from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from ebbflow.api.deps import get_today
from ebbflow.models.banking import Account
from tests.api.test_overview import Data

TODAY = date(2026, 11, 15)
JSON = {"Content-Type": "application/json"}


@pytest.fixture
def data(db_session: Session) -> Data:
    return Data(db_session)


@pytest.fixture
def api(client: TestClient) -> TestClient:
    client.app.dependency_overrides[get_today] = lambda: TODAY  # type: ignore[attr-defined]
    return client


def goal(**fields: Any) -> dict[str, Any]:
    body: dict[str, Any] = {"name": "Bike", "target": "1000.00", **fields}
    if "account_id" not in body:
        body.setdefault("saved", "0")
    return body


def create(api: TestClient, **fields: Any) -> dict[str, Any]:
    r = api.post("/api/goals", json=goal(**fields))
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def test_manual_goal(api: TestClient) -> None:
    created = create(api, name="  Bike  ", saved="250")
    assert created == {
        "id": created["id"],
        "name": "Bike",
        "target": "1000.00",
        "target_date": None,
        "account_id": None,
        "account_name": None,
        "currency": "EUR",
        "saved": "250.00",
        "percent": 25,
        "per_month": None,
        "state": "open",
    }
    assert api.get("/api/goals").json() == [created]


@pytest.mark.parametrize(
    ("saved", "target_date", "state", "percent", "per_month"),
    [
        ("0", "2027-02-01", "open", 0, "250.00"),  # Nov, Dec, Jan, Feb
        ("0", "2027-01-31", "open", 0, "333.34"),  # rounded up
        ("999.99", "2026-11-15", "open", 99, "0.01"),  # due today
        ("400", "2026-11-30", "open", 40, "600.00"),  # current month
        ("400", "2026-11-14", "overdue", 40, None),
        ("1000", "2026-11-14", "reached", 100, None),
        ("1500", "2027-02-01", "reached", 100, None),
    ],
)
def test_states(
    api: TestClient,
    saved: str,
    target_date: str,
    state: str,
    percent: int,
    per_month: str | None,
) -> None:
    g = create(api, saved=saved, target_date=target_date)
    assert (g["state"], g["percent"], g["per_month"]) == (state, percent, per_month)


def test_linked_account_uses_its_latest_balance(api: TestClient, data: Data) -> None:
    data.account()  # makes EUR the main currency
    usd = data.account("USD")
    g = create(api, account_id=usd, target_date="2026-12-01")
    assert (g["saved"], g["percent"], g["per_month"], g["state"]) == (None, None, None, "unknown")
    assert (g["account_name"], g["currency"]) == ("Bank", "USD")

    data.balance(usd, "2026-11-01", "900.00")
    data.balance(usd, "2026-11-10", "200.00")
    [g] = api.get("/api/goals").json()
    assert (g["saved"], g["percent"], g["per_month"]) == ("200.00", 20, "400.00")

    data.balance(usd, "2026-11-11", "-50.00")
    [g] = api.get("/api/goals").json()
    assert (g["saved"], g["percent"], g["per_month"]) == ("-50.00", 0, "525.00")


def test_account_deletion_keeps_the_goal(api: TestClient, data: Data, db_session: Session) -> None:
    account = data.account("USD")
    data.balance(account, "2026-11-01", "900.00")
    create(api, account_id=account)
    db_session.delete(db_session.get_one(Account, account))
    db_session.commit()
    db_session.expire_all()
    [g] = api.get("/api/goals").json()
    assert (g["account_id"], g["account_name"], g["saved"]) == (None, None, None)
    assert (g["state"], g["currency"]) == ("unknown", "USD")


def test_one_goal_per_account(api: TestClient, data: Data) -> None:
    first, second = data.account(), data.account()
    a = create(api, account_id=first)
    b = create(api, account_id=second)
    assert api.post("/api/goals", json=goal(account_id=first)).status_code == 409
    url = f"/api/goals/{b['id']}"
    assert api.put(url, json=goal(account_id=first)).status_code == 409
    r = api.put(f"/api/goals/{a['id']}", json=goal(account_id=first, name="Car"))
    assert r.status_code == 200
    assert r.json()["name"] == "Car"
    assert [g["account_id"] for g in api.get("/api/goals").json()] == [first, second]


def test_put_replaces_and_delete(api: TestClient, data: Data) -> None:
    account = data.account()
    g = create(api, account_id=account, target_date="2027-01-01")
    url = f"/api/goals/{g['id']}"
    r = api.put(url, json=goal(saved="10"))
    assert r.status_code == 200
    assert (r.json()["account_id"], r.json()["saved"], r.json()["target_date"]) == (
        None,
        "10.00",
        None,
    )
    assert api.delete(url, headers=JSON).status_code == 204
    assert api.get("/api/goals").json() == []
    assert api.delete(url, headers=JSON).status_code == 404
    assert api.put(url, json=goal()).status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"name": "x", "target": "1"},  # neither source
        {"name": "x", "target": "1", "saved": "1", "account_id": 1},
        goal(account_id=999999),
        goal(name="  "),
        goal(name="x" * 101),
        goal(name="a\x00b"),
        goal(target="0"),
        goal(target="1.001"),
        goal(saved="-1"),
        goal(saved="1000000000000.00"),
        goal(target_date="soon"),
    ],
)
def test_invalid_input(api: TestClient, body: dict[str, Any]) -> None:
    assert api.post("/api/goals", json=body).status_code == 422
    assert api.get("/api/goals").json() == []
