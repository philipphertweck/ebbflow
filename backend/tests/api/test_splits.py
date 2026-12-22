"""Notes, tags and split transactions; see docs/specs/2026-12-22-m11-transactions.md."""

from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from ebbflow.api.deps import get_today
from ebbflow.models.banking import Transaction
from tests.api.test_overview import Data

TODAY = date(2026, 12, 21)


@pytest.fixture
def data(db_session: Session) -> Data:
    return Data(db_session)


@pytest.fixture
def api(client: TestClient) -> TestClient:
    client.app.dependency_overrides[get_today] = lambda: TODAY  # type: ignore[attr-defined]
    return client


def add(data: Data, account: int, amount: str, category: str | None = None) -> int:
    data.tx(account, "2026-12-02", amount, category)
    return data.session.scalars(select(Transaction.id).order_by(Transaction.id.desc())).first() or 0


def split(api: TestClient, tx: int, *parts: tuple[int | None, str]) -> Any:
    body = {"parts": [{"category_id": c, "amount": a} for c, a in parts]}
    return api.put(f"/api/transactions/{tx}/splits", json=body)


def patch(api: TestClient, tx: int, **body: Any) -> Any:
    return api.patch(f"/api/transactions/{tx}", json=body)


def found(api: TestClient, **params: Any) -> list[int]:
    body = api.get("/api/transactions", params=params).json()
    assert body["total"] == len(body["items"])
    return sorted(i["id"] for i in body["items"])


def totals(api: TestClient) -> dict[tuple[int | None, str], tuple[str, int]]:
    items = api.get("/api/overview/categories").json()["items"]
    return {(i["category_id"], i["side"]): (i["total"], i["count"]) for i in items}


def test_split_and_remove(api: TestClient, data: Data) -> None:
    tx = add(data, data.account(), "-50.00", "groceries")
    groceries, household = data.category("groceries"), data.category("household")
    body = split(api, tx, (household, "-20"), (None, "-30.00")).json()
    assert body["splits"] == [
        {"category_id": household, "amount": "-20.00"},
        {"category_id": None, "amount": "-30.00"},
    ]
    assert (body["category_id"], body["amount"]) == (groceries, "-50.00")

    replaced = split(api, tx, (groceries, "-49.99"), (household, "-0.01")).json()
    assert [p["amount"] for p in replaced["splits"]] == ["-49.99", "-0.01"]

    assert split(api, tx).json()["splits"] == []
    assert totals(api) == {(groceries, "expense"): ("50.00", 1)}


@pytest.mark.parametrize(
    "amounts",
    [
        ["-50.00"],  # one part
        ["-60.00", "10.00"],  # wrong sign
        ["-50.00", "0.00"],  # zero
        ["-20.00", "-20.00"],  # sum too small
        ["-30.00", "-30.00"],  # sum too large
        ["-49.999", "-0.001"],  # more than two decimals
        ["NaN", "-1.00"],
        ["-2.50"] * 20 + ["-0.00"],  # 21 parts
    ],
)
def test_broken_parts_are_refused(api: TestClient, data: Data, amounts: list[str]) -> None:
    tx = add(data, data.account(), "-50.00")
    assert split(api, tx, *((None, a) for a in amounts)).status_code == 422
    assert api.get("/api/transactions").json()["items"][0]["splits"] == []


def test_split_limits_category_and_missing_transaction(api: TestClient, data: Data) -> None:
    account = data.account()
    tx = add(data, account, "20.00")
    assert split(api, tx, *((None, "1.00") for _ in range(20))).status_code == 200
    assert split(api, tx, (999999, "10.00"), (None, "10.00")).status_code == 422
    assert split(api, tx, (2**40, "10.00"), (None, "10.00")).status_code == 422
    zero = add(data, account, "0.00")
    assert split(api, zero, (None, "1.00"), (None, "-1.00")).status_code == 422
    assert split(api, 999999, (None, "1.00"), (None, "1.00")).status_code == 404


def test_sums_use_the_parts(api: TestClient, data: Data) -> None:
    a = data.account()
    groceries, household, transfer, salary = (
        data.category(k) for k in ("groceries", "household", "transfer", "salary")
    )
    receipt = add(data, a, "-100.00", "travel")
    split(api, receipt, (groceries, "-40"), (groceries, "-10"), (household, "-20"), (None, "-30"))
    refund = add(data, a, "15.00")
    split(api, refund, (household, "5.00"), (None, "10.00"))  # refund and uncategorized income
    moved = add(data, a, "-500.00", "groceries")
    split(api, moved, (transfer, "-450.00"), (groceries, "-50.00"))
    pay = add(data, a, "1000.00")
    split(api, pay, (salary, "900.00"), (transfer, "100.00"))
    add(data, a, "-1.00", "groceries")

    assert totals(api) == {
        (groceries, "expense"): ("101.00", 3),  # two parts of one receipt count once
        (household, "expense"): ("15.00", 2),
        (None, "expense"): ("30.00", 1),
        (None, "income"): ("10.00", 1),
        (salary, "income"): ("900.00", 1),
    }
    assert api.get("/api/overview/months", params={"months": 1}).json()["months"] == [
        {"month": "2026-12", "income": "910.00", "expenses": "146.00", "net": "764.00"}
    ]
    assert api.put(f"/api/budgets/{household}", json={"amount": "50"}).status_code == 200
    assert api.get("/api/budgets").json()["spent"] == "15.00"


def test_balance_curve_keeps_the_whole_amount(api: TestClient, data: Data) -> None:
    a = data.account()
    data.balance(a, "2026-12-21", "100.00")
    tx = add(data, a, "-50.00")
    before = api.get("/api/overview/balances", params={"days": 30}).json()
    split(api, tx, (data.category("transfer"), "-20"), (None, "-30"))
    assert api.get("/api/overview/balances", params={"days": 30}).json() == before


def test_filters_over_parts_and_paging(api: TestClient, data: Data) -> None:
    a = data.account()
    groceries, household = data.category("groceries"), data.category("household")
    twice = add(data, a, "-10.00", "travel")
    split(api, twice, (groceries, "-4"), (groceries, "-6"))
    mixed = add(data, a, "-10.00", "groceries")
    split(api, mixed, (household, "-4"), (None, "-6"))
    plain = add(data, a, "-10.00", "groceries")
    bare = add(data, a, "-10.00")
    covered = add(data, a, "-10.00")
    split(api, covered, (household, "-4"), (household, "-6"))

    assert found(api, category_id=groceries) == sorted([twice, plain])
    assert found(api, category_id=household) == sorted([mixed, covered])
    assert found(api, category_id=data.category("travel")) == []
    assert found(api, uncategorized=True) == sorted([mixed, bare])

    page = api.get("/api/transactions", params={"category_id": groceries, "limit": 1}).json()
    assert (page["total"], len(page["items"])) == (2, 1)
    assert page["items"][0]["amount"] == "-10.00"  # the whole amount, not the part
    whole = api.get("/api/transactions").json()
    assert whole["total"] == 5


def test_a_page_reads_all_splits_at_once(api: TestClient, data: Data, db_session: Session) -> None:
    a = data.account()
    for _ in range(3):
        split(api, add(data, a, "-2.00"), (None, "-1"), (None, "-1"))
    statements: list[str] = []

    def record(*args: Any) -> None:
        statements.append(args[2])

    event.listen(db_session.get_bind(), "before_cursor_execute", record)
    try:
        items = api.get("/api/transactions").json()["items"]
    finally:
        event.remove(db_session.get_bind(), "before_cursor_execute", record)
    assert [len(i["splits"]) for i in items] == [2, 2, 2]
    assert sum("FROM transaction_split \nWHERE" in s for s in statements) == 1


def test_deleting_a_category_leaves_uncategorized_parts(api: TestClient, data: Data) -> None:
    own = api.post("/api/categories", json={"name": "Own", "kind": "expense"}).json()["id"]
    a = data.account()
    tx = add(data, a, "-10.00")
    split(api, tx, (own, "-4"), (data.category("household"), "-6"))
    whole = add(data, a, "-1.00")
    api.put(f"/api/transactions/{whole}/category", json={"category_id": own})

    response = api.delete(f"/api/categories/{own}", headers={"Content-Type": "application/json"})
    assert response.status_code == 204
    items = {i["id"]: i for i in api.get("/api/transactions").json()["items"]}
    assert [p["category_id"] for p in items[tx]["splits"]] == [None, data.category("household")]
    assert (items[whole]["category_id"], items[whole]["category_source"]) == (None, None)


def test_note_and_tags(api: TestClient, data: Data) -> None:
    a = data.account()
    first, second = add(data, a, "-1.00"), add(data, a, "-2.00")
    body = patch(api, first, note="  for the\nparty ", tags=[" Urlaub ", "urlaub", "Büro"]).json()
    assert (body["note"], body["tags"]) == ("for the\nparty", ["Urlaub", "Büro"])

    # Left out stays; a known tag is reused in its spelling.
    assert patch(api, first).json()["tags"] == ["Urlaub", "Büro"]
    assert patch(api, second, tags=["URLAUB", "büro", "auto"]).json()["tags"] == [
        "Urlaub",
        "Büro",
        "auto",
    ]
    assert patch(api, second, note="x").json()["tags"] == ["Urlaub", "Büro", "auto"]
    assert api.get("/api/tags").json() == ["auto", "Büro", "Urlaub"]
    # The only transaction using a tag can change its spelling.
    assert patch(api, second, tags=["Auto"]).json()["tags"] == ["Auto"]

    assert found(api, tag="urlaub") == [first]
    assert found(api, tag="BÜRO") == [first]
    assert found(api, tag="Url") == []
    assert found(api, q="PARTY") == [first]

    assert patch(api, first, note="").json()["note"] is None
    assert patch(api, first, note=None, tags=[]).json()["tags"] == []
    assert api.get("/api/tags").json() == ["Auto"]
    assert patch(api, 999999, note="x").status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"note": "x" * 1001},
        {"note": "a\u0000b"},
        {"tags": ["x" * 51]},
        {"tags": ["  "]},
        {"tags": ["a\u0000"]},
        {"tags": [f"t{i}" for i in range(21)]},
    ],
)
def test_note_and_tag_limits(api: TestClient, data: Data, body: dict[str, Any]) -> None:
    tx = add(data, data.account(), "-1.00")
    assert patch(api, tx, **body).status_code == 422


def test_note_and_tag_maxima(api: TestClient, data: Data) -> None:
    tx = add(data, data.account(), "-1.00")
    tags = [f"{i:050}" for i in range(20)]
    assert patch(api, tx, note="x" * 1000, tags=tags).status_code == 200
    for params in ({"q": "a\u0000"}, {"tag": "a\u0000"}):
        assert api.get("/api/transactions", params=params).status_code == 422
