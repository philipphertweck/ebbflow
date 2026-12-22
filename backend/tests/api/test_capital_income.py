from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from ebbflow.api.deps import get_today
from ebbflow.models.banking import Account, Transaction, TransactionSplit
from tests.api.test_overview import Data

TODAY = date(2026, 12, 22)


@pytest.fixture
def data(db_session: Session) -> Data:
    return Data(db_session)


@pytest.fixture
def api(client: TestClient) -> TestClient:
    client.app.dependency_overrides[get_today] = lambda: TODAY  # type: ignore[attr-defined]
    return client


def tx(
    data: Data,
    account: int,
    day: str,
    amount: str,
    tax: str | None,
    name: str | None = "Demo AG",
    category: str | None = "capital_income",
    parts: list[tuple[str | None, str]] | None = None,
    hint: str | None = None,
) -> None:
    data.tx(account, day, amount, category)
    t = data.session.query(Transaction).order_by(Transaction.id.desc()).first()
    assert t is not None
    t.counterparty_name = name
    t.category_hint = hint
    t.tax = None if tax is None else Decimal(tax)
    for key, part in parts or []:
        data.session.add(
            TransactionSplit(
                transaction_id=t.id,
                category_id=None if key is None else data.category(key),
                amount=Decimal(part),
            )
        )
    data.session.flush()


def get(api: TestClient, **params: Any) -> Any:
    r = api.get("/api/capital-income", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def sums(entry: dict[str, Any]) -> tuple[Any, ...]:
    return tuple(entry[k] for k in ("received", "tax", "before_tax", "unknown_tax"))


def test_empty(api: TestClient) -> None:
    body = get(api)
    assert (body["year"], body["years"], body["accounts"], body["currency"]) == (
        2026,
        [2026],
        [],
        "EUR",
    )
    assert sums(body) == ("0.00", "0.00", "0.00", 0) and body["other_tax"] == "0.00"
    assert body["unknown_other_tax"] == 0


def test_sums_payers_and_other_taxes(api: TestClient, data: Data) -> None:
    a = data.account()
    tx(data, a, "2026-01-01", "10.00", "2.00", "demo ag")
    tx(data, a, "2026-12-31", "20.00", "4.00", "Demo AG")
    tx(data, a, "2026-05-01", "50.00", "0.00", "Zinsen")
    tx(data, a, "2026-06-01", "-5.00", "-1.00", "Zinsen")  # a refund
    tx(data, a, "2026-07-01", "200.00", "3.00", category="savings")  # a sale
    tx(data, a, "2026-01-02", "-0.19", "0.19", category="taxes")  # advance lump sum
    tx(data, a, "2026-02-01", "-4.00", None, category=None)  # nothing to do with it
    tx(data, a, "2025-12-31", "1.00", None)
    tx(data, a, "2027-01-01", "1.00", "0.00")

    body = get(api)
    assert body["years"] == [2027, 2026, 2025]
    assert sums(body) == ("75.00", "5.00", "80.00", 0) and body["other_tax"] == "3.19"
    [account] = body["accounts"]
    assert (account["account_id"], account["name"], account["other_tax"]) == (a, "Bank", "3.19")
    assert sums(account) == sums(body)
    assert [(p["name"], p["count"], *sums(p)) for p in account["payers"]] == [
        ("Zinsen", 2, "45.00", "-1.00", "44.00", 0),
        ("Demo AG", 2, "30.00", "6.00", "36.00", 0),
    ]

    before = get(api, year=2025)
    assert before["year"] == 2025 and sums(before) == ("1.00", "0.00", None, 1)
    assert sums(before["accounts"][0]["payers"][0]) == ("1.00", "0.00", None, 1)


def test_one_unknown_tax_hides_the_amount_before_tax(api: TestClient, data: Data) -> None:
    a, b = data.account(), data.account()
    tx(data, a, "2026-03-01", "10.00", "2.00")
    tx(data, a, "2026-03-02", "5.00", None, None)
    tx(data, b, "2026-03-03", "1.00", "0.00")
    body = get(api)
    assert sums(body) == ("16.00", "2.00", None, 1)
    first, second = body["accounts"]
    assert sums(first) == ("15.00", "2.00", None, 1)
    assert sums(second) == ("1.00", "0.00", "1.00", 0)
    assert [(p["name"], p["before_tax"]) for p in first["payers"]] == [
        ("Demo AG", "12.00"),
        (None, None),
    ]


def test_sales_with_unknown_tax_are_counted_and_listed(api: TestClient, data: Data) -> None:
    a, b = data.account(), data.account()
    sale: dict[str, Any] = {"category": "savings", "hint": "savings"}
    tx(data, a, "2026-03-01", "100.00", None, **sale)
    tx(data, a, "2026-03-02", "100.00", "3.00", **sale)
    tx(data, b, "2025-03-01", "50.00", None, **sale)
    # not sales with an unknown tax: a purchase, and incoming money without the hint
    tx(data, b, "2024-03-01", "-50.00", None, **sale)
    tx(data, b, "2023-03-01", "50.00", None, category="savings")
    # booked as income, it is missing there and not a second time
    tx(data, a, "2026-03-03", "5.00", None, hint="savings")

    body = get(api)
    assert body["years"] == [2026, 2025]
    assert (body["other_tax"], body["unknown_other_tax"], body["unknown_tax"]) == ("3.00", 1, 1)
    [account] = body["accounts"]
    assert account["unknown_other_tax"] == 1

    before = get(api, year=2025)
    [account] = before["accounts"]
    assert (account["account_id"], account["payers"], before["unknown_other_tax"]) == (b, [], 1)
    assert before["other_tax"] == "0.00"


def test_splits(api: TestClient, data: Data) -> None:
    a = data.account()
    # two income parts: both received, the tax once
    tx(
        data,
        a,
        "2026-03-01",
        "10.00",
        "2.00",
        category=None,
        parts=[("capital_income", "3.00"), ("capital_income", "4.00"), ("salary", "3.00")],
    )
    # split away from capital income entirely: its tax is one of the others
    tx(data, a, "2026-03-02", "8.00", "1.00", parts=[("salary", "4.00"), (None, "4.00")])
    body = get(api)
    assert sums(body) == ("7.00", "2.00", "9.00", 0) and body["other_tax"] == "1.00"
    assert body["accounts"][0]["payers"][0]["count"] == 1


def test_other_currencies_and_accounts_without_anything_are_left_out(
    api: TestClient, data: Data
) -> None:
    eur, usd, idle = data.account(), data.account("USD"), data.account()
    tx(data, eur, "2026-03-01", "10.00", "1.00")
    tx(data, usd, "2024-03-01", "99.00", "9.00")
    tx(data, idle, "2026-03-01", "100.00", "0.00", category="savings")
    renamed = data.session.get(Account, eur)
    assert renamed is not None
    renamed.display_name = "Mine"
    body = get(api)
    assert body["other_currencies"] == ["USD"] and body["years"] == [2026]
    assert [(x["account_id"], x["name"]) for x in body["accounts"]] == [(eur, "Mine")]
    assert body["received"] == "10.00"


@pytest.mark.parametrize("year, status", [(1970, 200), (2027, 200), (1969, 422), (2028, 422)])
def test_year_bounds(api: TestClient, year: int, status: int) -> None:
    assert api.get("/api/capital-income", params={"year": year}).status_code == status


def test_needs_a_login(anonymous_client: TestClient) -> None:
    assert anonymous_client.get("/api/capital-income").status_code == 401
