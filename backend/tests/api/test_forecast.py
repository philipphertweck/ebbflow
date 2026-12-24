from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from ebbflow.api.deps import get_today
from ebbflow.connectors.demo import DemoConnector
from ebbflow.domain import AccountInfo, PositionRow, TransactionRow
from ebbflow.models.banking import (
    Account,
    BalanceSnapshot,
    Category,
    Connection,
    RecurringDismissal,
    Transaction,
)

TODAY = date(2026, 12, 21)
MONTHS = ("2026-10", "2026-11", "2026-12")


class Data:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.connection = Connection(connector_id="fake", label="Main", fields={})
        session.add(self.connection)
        session.flush()
        self.n = 0

    def account(
        self, external_id: str, kind: str = "current", currency: str = "EUR", balance: str = ""
    ) -> int:
        a = Account(
            connection_id=self.connection.id,
            external_id=external_id,
            bank_name=external_id,
            kind=kind,
            currency=currency,
        )
        self.session.add(a)
        self.session.flush()
        if balance:
            self.session.add(BalanceSnapshot(account_id=a.id, date=TODAY, balance=Decimal(balance)))
        return a.id

    def tx(
        self,
        account: int,
        day: str | date,
        amount: str | Decimal,
        name: str | None,
        iban: str | None = None,
        category: str | None = None,
    ) -> None:
        self.n += 1
        category_id = None
        if category is not None:
            category_id = self.session.scalars(
                select(Category.id).where(Category.key == category)
            ).one()
        self.session.add(
            Transaction(
                account_id=account,
                external_key=f"k{self.n}",
                booking_date=date.fromisoformat(str(day)),
                amount=Decimal(amount),
                currency="EUR",
                counterparty_name=name,
                counterparty_iban=iban,
                category_id=category_id,
                raw={},
            )
        )
        self.session.flush()

    def monthly(self, account: int, day: int, amount: str, name: str, **kwargs: Any) -> None:
        for month in MONTHS:
            self.tx(account, f"{month}-{day:02d}", amount, name, **kwargs)


@pytest.fixture
def data(db_session: Session) -> Data:
    return Data(db_session)


@pytest.fixture
def api(client: TestClient) -> TestClient:
    client.app.dependency_overrides[get_today] = lambda: TODAY  # type: ignore[attr-defined]
    return client


def get(api: TestClient, path: str) -> Any:
    r = api.get(f"/api/{path}")
    assert r.status_code == 200, r.text
    return r.json()


def names(api: TestClient) -> set[tuple[int, str]]:
    return {(i["account_id"], i["name"]) for i in get(api, "recurring")["items"]}


def test_item_fields(api: TestClient, data: Data) -> None:
    a = data.account("a")
    data.monthly(a, 5, "-9.99", "Acme 42 GmbH", category="telecom")
    (item,) = get(api, "recurring")["items"]
    category_id = item.pop("category_id")
    assert category_id is not None
    assert item == {
        "account_id": a,
        "counterparty_key": "acme gmbh",
        "name": "Acme 42 GmbH",
        "direction": "out",
        "interval": "monthly",
        "amount": "-9.99",
        "currency": "EUR",
        "monthly_amount": "-9.99",
        "next_date": "2027-01-05",
        "last_date": "2026-12-05",
        "count": 3,
        "dismissed": False,
    }


def test_dismiss_and_restore(api: TestClient, data: Data) -> None:
    a = data.account("a", balance="100.00")
    data.monthly(a, 5, "-9.99", "Acme")
    body = {
        "account_id": a,
        "counterparty_key": "acme",
        "direction": "out",
        "interval": "monthly",
        "dismissed": True,
    }
    for _ in range(2):
        assert api.put("/api/recurring/dismissal", json=body).status_code == 204
    assert [i["dismissed"] for i in get(api, "recurring")["items"]] == [True]
    forecast = get(api, "forecast")
    assert forecast["upcoming"] == []
    assert forecast["everyday_per_day"] == "0.33"  # 9.99 / 30: everyday spending now

    for _ in range(2):
        r = api.put("/api/recurring/dismissal", json=body | {"dismissed": False})
        assert r.status_code == 204
    assert [i["dismissed"] for i in get(api, "recurring")["items"]] == [False]
    forecast = get(api, "forecast")
    assert [u["name"] for u in forecast["upcoming"]] == ["Acme"]
    assert forecast["everyday_per_day"] == "0.00"
    assert data.session.scalars(select(RecurringDismissal)).all() == []


@pytest.mark.parametrize(
    "change,status",
    [
        ({"account_id": 999}, 404),
        ({"counterparty_key": "x" * 256}, 422),
        ({"counterparty_key": ""}, 422),
        ({"direction": "up"}, 422),
        ({"interval": "daily"}, 422),
    ],
)
def test_dismissal_validation(
    api: TestClient, data: Data, change: dict[str, Any], status: int
) -> None:
    body = {
        "account_id": data.account("a"),
        "counterparty_key": "x" * 255,
        "direction": "out",
        "interval": "monthly",
        "dismissed": True,
    }
    assert api.put("/api/recurring/dismissal", json=body | change).status_code == status


def test_transfers_settlement_kinds_and_currency(api: TestClient, data: Data) -> None:
    giro = data.account("DE11 0000", balance="1000.00")
    visa = data.account("visa-1", "credit_card", balance="-200.00")
    savings = data.account("DE22", "instant_savings", balance="5000.00")
    usd = data.account("usd", currency="USD", balance="7.00")
    # Between covered accounts: left out, however the IBAN is written.
    data.monthly(giro, 2, "-300.00", "Card", category="card_settlement")
    data.monthly(visa, 2, "300.00", "Me", iban="de110000")
    data.monthly(giro, 3, "-50.00", "Own visa", iban="VISA-1")
    # To and from savings: the covered side counts.
    data.monthly(giro, 4, "-100.00", "Savings plan", iban="DE22", category="savings")
    data.monthly(savings, 4, "100.00", "From giro", iban="DE110000")
    data.monthly(savings, 8, "2.00", "Interest")
    data.monthly(usd, 5, "-1.00", "Dollar")

    assert names(api) == {(giro, "Savings plan"), (savings, "Interest")}
    forecast = get(api, "forecast")
    assert (forecast["currency"], forecast["other_currencies"]) == ("EUR", ["USD"])
    assert forecast["start_balance"] == "800.00"
    assert [(u["name"], u["amount"]) for u in forecast["upcoming"]] == [("Savings plan", "-100.00")]
    assert forecast["everyday_per_day"] == "0.00"
    assert forecast["enough_history"] is True
    assert forecast["month_ends"] == [
        {"month": "2026-12", "balance": "800.00"},
        {"month": "2027-01", "balance": "700.00"},
        {"month": "2027-02", "balance": "600.00"},
        {"month": "2027-03", "balance": "500.00"},
    ]
    points = {p["date"]: p["balance"] for p in forecast["points"]}
    assert all(points[d] == b for d, b in [("2026-12-31", "800.00"), ("2027-03-31", "500.00")])
    assert next(iter(points)) == "2026-12-21" and len(points) == 101


def test_month_end_today(api: TestClient, data: Data) -> None:
    data.account("a", balance="10.00")
    api.app.dependency_overrides[get_today] = lambda: date(2026, 12, 31)  # type: ignore[attr-defined]
    assert get(api, "forecast")["month_ends"][0] == {"month": "2026-12", "balance": "10.00"}


def test_no_data_at_all(api: TestClient) -> None:
    assert get(api, "recurring") == {"items": []}
    body = get(api, "forecast")
    assert (body["start_balance"], body["everyday_per_day"]) == ("0.00", "0.00")
    assert body["enough_history"] is False and body["upcoming"] == []
    assert {p["balance"] for p in body["points"]} == {"0.00"}
    assert len(body["month_ends"]) == 4


class Sink:
    def __init__(self, data: Data) -> None:
        self.data = data
        self.ids: dict[str, int] = {}

    def account(self, info: AccountInfo) -> None:
        self.ids[info.external_id] = self.data.account(info.external_id, info.kind.value)

    def balance(self, external_id: str, day: date, amount: Decimal) -> None:
        self.data.session.add(
            BalanceSnapshot(account_id=self.ids[external_id], date=day, balance=amount)
        )

    def transactions(self, external_id: str, rows: list[TransactionRow], available: bool) -> None:
        for r in rows:
            self.data.tx(
                self.ids[external_id],
                r.booking_date,
                r.amount,
                r.counterparty_name,
                r.counterparty_iban,
            )

    def positions(self, external_id: str, rows: list[PositionRow]) -> None: ...

    def note(self, code: str, text: str, **params: str | int) -> None:
        pass


class Challenge:
    def await_approval(self, message: str, is_approved: Callable[[], bool]) -> None:
        pass

    def ask(self, message: str) -> str:
        return "123456"


@pytest.mark.parametrize("login,history", [("alice", 100), ("bob", 200), ("carol", 400)])
def test_demo_rows_end_to_end(api: TestClient, data: Data, login: str, history: int) -> None:
    sink = Sink(data)
    DemoConnector(today=lambda: TODAY).sync(
        {"login": login, "pin": "1"},
        lambda _ext: TODAY - timedelta(days=history),
        sink,
        Challenge(),
    )
    giro = sink.ids["demo-giro"]
    found = get(api, "recurring")["items"]
    items = {i["name"]: i for i in found}
    assert {i["name"] for i in found if i["account_id"] == giro} == {
        "Demo Arbeitgeber GmbH",
        "Demo Hausverwaltung",
        "Demo Streaming",
        "Demo Stadtwerke",
    }
    assert not [i for i in found if i["account_id"] == sink.ids["demo-visa"]]
    assert {i["interval"] for i in items.values()} == {"monthly"}
    assert items["Demo Hausverwaltung"]["amount"] == "-820.00"
    assert items["Demo Hausverwaltung"]["next_date"] == "2027-01-03"
    assert items["Demo Streaming"]["amount"] == "-12.99"
    assert 55 <= -Decimal(items["Demo Stadtwerke"]["amount"]) <= 90
    forecast = get(api, "forecast")
    assert forecast["enough_history"] is True
    assert Decimal(forecast["everyday_per_day"]) > 0
    assert [u["name"] for u in forecast["upcoming"]] == [
        "Demo Arbeitgeber GmbH",
        "Demo Hausverwaltung",
        "Demo Streaming",
        "Demo Stadtwerke",
    ]


def test_covered_balances_end_where_the_forecast_starts(api: TestClient, data: Data) -> None:
    giro = data.account("giro", balance="1000.00")
    data.account("visa", "credit_card", balance="-200.00")
    data.account("savings", "instant_savings", balance="5000.00")
    data.account("usd", currency="USD", balance="7.00")
    data.tx(giro, "2026-12-20", "-50.00", "Shop")

    past = get(api, "overview/balances?days=30&covered=true")
    assert len(past["points"]) == 30
    assert past["points"][-1] == {"date": "2026-12-21", "balance": "800.00"}
    assert past["points"][-3]["balance"] == "850.00"
    assert get(api, "forecast")["start_balance"] == "800.00"
    assert get(api, "overview/balances?days=30")["points"][-1]["balance"] == "5800.00"
