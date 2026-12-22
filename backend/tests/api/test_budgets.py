from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from ebbflow.api.deps import get_today
from tests.api.test_overview import Data

TODAY = date(2026, 12, 21)
JSON = {"Content-Type": "application/json"}


@pytest.fixture
def data(db_session: Session) -> Data:
    return Data(db_session)


@pytest.fixture
def api(client: TestClient) -> TestClient:
    client.app.dependency_overrides[get_today] = lambda: TODAY  # type: ignore[attr-defined]
    return client


def put(api: TestClient, category_id: int, amount: str) -> Any:
    return api.put(f"/api/budgets/{category_id}", json={"amount": amount})


def test_empty(api: TestClient) -> None:
    assert api.get("/api/budgets").json() == {
        "currency": "EUR",
        "other_currencies": [],
        "month": "2026-12",
        "items": [],
        "amount": "0.00",
        "spent": "0.00",
        "remaining": "0.00",
    }


def test_spent_remaining_and_sums(api: TestClient, data: Data) -> None:
    eur, usd = data.account(), data.account("USD")
    data.tx(eur, "2026-12-02", "-80.00", "groceries")
    data.tx(eur, "2026-12-03", "30.00", "groceries")  # refund
    data.tx(usd, "2026-12-03", "-999.00", "groceries")  # other currency
    data.tx(eur, "2026-12-04", "-10.00", "dining")
    data.tx(eur, "2026-12-05", "25.00", "dining")  # more refunded than spent
    data.tx(eur, "2026-12-06", "-500.00", "transfer")
    data.tx(eur, "2026-11-30", "-7.00", "groceries")
    data.tx(eur, "2026-12-01", "-3.00", "travel")  # no budget
    groceries, dining, health = (data.category(k) for k in ("groceries", "dining", "health"))
    for category, amount in ((groceries, "40"), (dining, "20.00"), (health, "15.50")):
        assert put(api, category, amount).status_code == 200

    body = api.get("/api/budgets").json()
    assert body["other_currencies"] == ["USD"]
    expected = {
        groceries: ("40.00", "50.00", "-10.00"),
        dining: ("20.00", "-15.00", "35.00"),
        health: ("15.50", "0.00", "15.50"),
    }
    assert [i["category_id"] for i in body["items"]] == sorted(expected)
    for item in body["items"]:
        assert (item["amount"], item["spent"], item["remaining"]) == expected[item["category_id"]]
    assert (body["amount"], body["spent"], body["remaining"]) == ("75.50", "35.00", "40.50")

    november = api.get("/api/budgets", params={"month": "2026-11"}).json()
    assert november["month"] == "2026-11"
    assert november["spent"] == "7.00"
    assert api.get("/api/budgets", params={"month": "2026-13"}).status_code == 422


def test_put_changes_and_delete_removes(api: TestClient, data: Data) -> None:
    category = data.category("groceries")
    assert put(api, category, "5").json() == {"category_id": category, "amount": "5.00"}
    assert put(api, category, "6.50").json()["amount"] == "6.50"
    [item] = api.get("/api/budgets").json()["items"]
    assert item["amount"] == "6.50"
    assert api.delete(f"/api/budgets/{category}", headers=JSON).status_code == 204
    assert api.get("/api/budgets").json()["items"] == []
    assert api.delete(f"/api/budgets/{category}", headers=JSON).status_code == 404


@pytest.mark.parametrize("key", ["transfer", "salary"])
def test_only_expense_categories(api: TestClient, data: Data, key: str) -> None:
    assert put(api, data.category(key), "10").status_code == 422


@pytest.mark.parametrize("amount", ["0", "-1", "1.001", "1000000000000.00", "NaN"])
def test_invalid_amount(api: TestClient, data: Data, amount: str) -> None:
    assert put(api, data.category("groceries"), amount).status_code == 422


def test_unknown_category(api: TestClient) -> None:
    assert put(api, 999999, "10").status_code == 404


def test_deleting_the_category_removes_the_budget(api: TestClient) -> None:
    category = api.post("/api/categories", json={"name": "Pets", "kind": "expense"}).json()["id"]
    assert put(api, category, "10").status_code == 200
    assert api.delete(f"/api/categories/{category}", headers=JSON).status_code == 204
    assert api.get("/api/budgets").json()["items"] == []
