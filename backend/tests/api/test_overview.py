from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from ebbflow.api.deps import get_today
from ebbflow.models.banking import Account, BalanceSnapshot, Category, Connection, Transaction

TODAY = date(2026, 12, 21)


class Data:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.connection = Connection(connector_id="fake", label="Main", fields={})
        session.add(self.connection)
        session.flush()
        self.n = 0

    def category(self, key: str) -> int:
        return self.session.scalars(select(Category.id).where(Category.key == key)).one()

    def account(self, currency: str = "EUR") -> int:
        self.n += 1
        a = Account(
            connection_id=self.connection.id,
            external_id=f"a{self.n}",
            bank_name="Bank",
            kind="current",
            currency=currency,
        )
        self.session.add(a)
        self.session.flush()
        return a.id

    def tx(self, account: int, day: str, amount: str, category: str | None = None) -> None:
        self.n += 1
        self.session.add(
            Transaction(
                account_id=account,
                external_key=f"k{self.n}",
                booking_date=date.fromisoformat(day),
                amount=Decimal(amount),
                currency="EUR",
                category_id=None if category is None else self.category(category),
                raw={},
            )
        )
        self.session.flush()

    def balance(self, account: int, day: str, amount: str) -> None:
        self.session.add(
            BalanceSnapshot(
                account_id=account, date=date.fromisoformat(day), balance=Decimal(amount)
            )
        )
        self.session.flush()


@pytest.fixture
def data(db_session: Session) -> Data:
    return Data(db_session)


@pytest.fixture
def api(client: TestClient) -> TestClient:
    client.app.dependency_overrides[get_today] = lambda: TODAY  # type: ignore[attr-defined]
    return client


def get(api: TestClient, path: str, **params: Any) -> Any:
    r = api.get(f"/api/overview/{path}", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_months_sides_refunds_and_transfers(api: TestClient, data: Data) -> None:
    a = data.account()
    data.tx(a, "2026-12-01", "-50.00", "groceries")
    data.tx(a, "2026-12-02", "10.00", "groceries")  # refund
    data.tx(a, "2026-12-03", "-5.00")
    data.tx(a, "2026-12-03", "7.00")
    data.tx(a, "2026-12-04", "1000.00", "salary")
    data.tx(a, "2026-12-05", "-300.00", "transfer")
    data.tx(a, "2026-12-05", "300.00", "savings")
    assert get(api, "months", months=1)["months"] == [
        {"month": "2026-12", "income": "1007.00", "expenses": "45.00", "net": "962.00"}
    ]


def test_months_borders_zeros_and_year_change(api: TestClient, data: Data) -> None:
    a = data.account()
    data.tx(a, "2025-10-31", "-99.00")  # before the range
    data.tx(a, "2025-11-30", "-1.00")
    data.tx(a, "2026-01-01", "-2.00")
    data.tx(a, "2026-12-31", "-3.00")  # later in the current month
    data.tx(a, "2027-01-01", "-99.00")  # after the range
    months = get(api, "months", months=14)["months"]
    assert [m["month"] for m in months][:3] == ["2025-11", "2025-12", "2026-01"]
    assert len(months) == 14
    assert [m["expenses"] for m in months][:3] == ["1.00", "0.00", "2.00"]
    assert months[1] == {"month": "2025-12", "income": "0.00", "expenses": "0.00", "net": "0.00"}
    assert months[-1]["expenses"] == "3.00"


def test_categories_largest_first_and_both_uncategorized_sides(api: TestClient, data: Data) -> None:
    a = data.account()
    data.tx(a, "2026-11-30", "-500.00", "housing")  # other month
    data.tx(a, "2026-12-01", "-50.00", "groceries")
    data.tx(a, "2026-12-31", "10.00", "groceries")
    data.tx(a, "2026-12-03", "-5.00")
    data.tx(a, "2026-12-03", "70.00")
    data.tx(a, "2026-12-05", "-300.00", "transfer")
    groceries = data.category("groceries")
    body = get(api, "categories", month="2026-12")
    assert body["items"] == [
        {"category_id": None, "side": "income", "total": "70.00", "count": 1},
        {"category_id": groceries, "side": "expense", "total": "40.00", "count": 2},
        {"category_id": None, "side": "expense", "total": "5.00", "count": 1},
    ]
    assert get(api, "categories") == body  # default: the current month


def test_currency_mix_and_account_filter(api: TestClient, data: Data) -> None:
    eur, eur2, usd, chf = (data.account(c) for c in ("EUR", "EUR", "USD", "CHF"))
    for account, amount in ((eur, "-1.00"), (eur2, "-2.00"), (usd, "-4.00"), (chf, "-8.00")):
        data.tx(account, "2026-12-01", amount)
        data.balance(account, "2026-12-01", amount)
    body = get(api, "months", months=1)
    assert (body["currency"], body["other_currencies"]) == ("EUR", ["CHF", "USD"])
    assert body["months"][0]["expenses"] == "3.00"
    assert get(api, "categories")["items"][0]["total"] == "3.00"
    assert get(api, "balances", days=7)["points"][-1]["balance"] == "-3.00"

    for path in ("months", "categories", "balances"):
        body = get(api, path, account_id=usd)
        assert (body["currency"], body["other_currencies"]) == ("USD", [])
    assert get(api, "months", months=1, account_id=usd)["months"][0]["expenses"] == "4.00"
    assert get(api, "categories", account_id=eur2)["items"][0]["total"] == "2.00"
    assert get(api, "balances", account_id=usd)["points"][-1]["balance"] == "-4.00"


def test_first_currency_by_name_without_eur(api: TestClient, data: Data) -> None:
    data.account("USD")
    data.account("CHF")
    body = get(api, "months")
    assert (body["currency"], body["other_currencies"]) == ("CHF", ["USD"])


@pytest.mark.parametrize("path", ["months", "categories", "balances"])
def test_unknown_account_404(api: TestClient, path: str) -> None:
    assert api.get(f"/api/overview/{path}", params={"account_id": 999}).status_code == 404


@pytest.mark.parametrize(
    "path,params",
    [
        ("months", {"months": 0}),
        ("months", {"months": 37}),
        ("categories", {"month": "2026-13"}),
        ("categories", {"month": "2026-00"}),
        ("categories", {"month": "0000-01"}),
        ("categories", {"month": "2026-1"}),
        ("categories", {"month": "2026-12-01"}),
        ("balances", {"days": 6}),
        ("balances", {"days": 1101}),
    ],
)
def test_bounds_422(api: TestClient, path: str, params: dict[str, Any]) -> None:
    assert api.get(f"/api/overview/{path}", params=params).status_code == 422


def test_last_possible_month(api: TestClient) -> None:
    assert get(api, "categories", month="9999-12")["items"] == []


def balances(body: Any) -> dict[str, str]:
    return {p["date"]: p["balance"] for p in body["points"]}


def test_balance_rolls_back_and_forward_from_latest_snapshot(api: TestClient, data: Data) -> None:
    a = data.account()
    data.balance(a, "2026-12-10", "999.00")  # ignored: only the latest counts
    data.balance(a, "2026-12-18", "100.00")
    data.tx(a, "2026-12-16", "-10.00")
    data.tx(a, "2026-12-18", "-1.00")
    data.tx(a, "2026-12-18", "-2.00")
    data.tx(a, "2026-12-20", "50.00")  # after the snapshot
    data.tx(a, "2026-12-23", "-70.00")  # in the future
    body = get(api, "balances", days=7)
    assert balances(body) == {
        "2026-12-15": "113.00",  # held constant before the first transaction
        "2026-12-16": "103.00",
        "2026-12-17": "103.00",
        "2026-12-18": "100.00",
        "2026-12-19": "100.00",
        "2026-12-20": "150.00",
        "2026-12-21": "150.00",
    }
    assert body["complete_from"] == "2026-12-16"


def test_balance_account_without_transactions_and_without_snapshot(
    api: TestClient, data: Data
) -> None:
    steps = data.account()
    data.balance(steps, "2026-12-17", "10.00")
    data.balance(steps, "2026-12-20", "30.00")
    moving = data.account()
    data.balance(moving, "2026-12-21", "5.00")
    data.tx(moving, "2026-01-01", "1.00")
    hidden = data.account()
    data.tx(hidden, "2026-12-19", "1000.00")  # no snapshot: left out
    body = get(api, "balances", days=7)
    assert list(balances(body).values()) == [
        "15.00",
        "15.00",
        "15.00",
        "15.00",
        "15.00",
        "35.00",
        "35.00",
    ]
    assert body["complete_from"] == "2026-12-17"
    assert get(api, "balances", account_id=hidden)["complete_from"] is None


def test_complete_from_may_be_before_the_first_point(api: TestClient, data: Data) -> None:
    a = data.account()
    data.balance(a, "2026-01-01", "1.00")
    body = get(api, "balances", days=7)
    assert body["complete_from"] == "2026-01-01"
    assert body["points"][0]["date"] == "2026-12-15"


def test_no_data_at_all(api: TestClient) -> None:
    months = get(api, "months")
    assert (months["currency"], months["other_currencies"]) == ("EUR", [])
    assert len(months["months"]) == 12
    assert get(api, "categories")["items"] == []
    body = get(api, "balances")
    assert len(body["points"]) == 365
    assert {p["balance"] for p in body["points"]} == {"0.00"}
    assert body["complete_from"] is None
