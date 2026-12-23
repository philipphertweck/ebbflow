from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from ebbflow.categorize import recategorize
from ebbflow.models.banking import Account, Transaction


def ids(client: TestClient) -> dict[str, int]:
    return {c["key"]: c["id"] for c in client.get("/api/categories").json() if c["key"]}


def make_tx(session: Session, account_id: int, key: str, name: str | None) -> int:
    t = Transaction(
        account_id=account_id,
        external_key=key,
        booking_date=date(2026, 12, 10),
        amount=Decimal("-1.00"),
        currency="EUR",
        counterparty_name=name,
        raw={},
    )
    session.add(t)
    session.flush()
    return t.id


def tx(client: TestClient, tx_id: int) -> dict[str, Any]:
    items = client.get("/api/transactions", params={"limit": 200}).json()["items"]
    return next(i for i in items if i["id"] == tx_id)


def set_category(
    client: TestClient, tx_id: int, category_id: int | None, learn: bool = False
) -> Any:
    return client.put(
        f"/api/transactions/{tx_id}/category", json={"category_id": category_id, "learn": learn}
    )


def delete(client: TestClient, url: str) -> Any:
    return client.request("DELETE", url, json={})


@pytest.fixture
def shop(client: TestClient, db_session: Session, seeded: dict[str, int]) -> dict[str, int]:
    acc = seeded["account"]
    return {
        "a": make_tx(db_session, acc, "a", "Anna Laden 1"),
        "b": make_tx(db_session, acc, "b", "Anna Laden 2"),
        "c": make_tx(db_session, acc, "c", "Anna Laden"),
        "paypal": make_tx(db_session, acc, "p", "PayPal Europe"),
        "account": acc,
    }


def test_list_categories_sorted_by_kind_then_id(client: TestClient) -> None:
    body = client.get("/api/categories").json()
    assert len(body) == 26
    assert set(body[0]) == {"id", "key", "name", "kind"}
    assert [(c["kind"], c["id"]) for c in body] == sorted((c["kind"], c["id"]) for c in body)


def test_create_rename_delete_own_category(client: TestClient) -> None:
    r = client.post("/api/categories", json={"name": "  Hobby ", "kind": "expense"})
    assert r.status_code == 201
    own = r.json()
    assert (own["key"], own["name"], own["kind"]) == (None, "Hobby", "expense")
    r = client.patch(f"/api/categories/{own['id']}", json={"name": "Sport"})
    assert r.json()["name"] == "Sport"
    assert delete(client, f"/api/categories/{own['id']}").status_code == 204
    assert own["id"] not in [c["id"] for c in client.get("/api/categories").json()]


@pytest.mark.parametrize(
    "body",
    [
        {"name": "  ", "kind": "expense"},
        {"name": "x" * 101, "kind": "expense"},
        {"name": "x", "kind": "other"},
        {"name": "x"},
    ],
)
def test_create_category_422(client: TestClient, body: dict[str, str]) -> None:
    assert client.post("/api/categories", json=body).status_code == 422


def test_rename_and_reset_built_in(client: TestClient) -> None:
    url = f"/api/categories/{ids(client)['groceries']}"
    assert client.patch(url, json={"name": "Essen"}).json()["name"] == "Essen"
    assert client.patch(url, json={"name": None}).json()["name"] is None


def test_patch_category_errors(client: TestClient) -> None:
    own = client.post("/api/categories", json={"name": "Hobby", "kind": "expense"}).json()
    url = f"/api/categories/{own['id']}"
    r = client.patch(url, json={"name": None})
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["body", "name"]
    for body in ({}, {"name": ""}):
        assert client.patch(url, json=body).status_code == 422
    assert client.patch("/api/categories/999999", json={"name": "x"}).status_code == 404


def test_delete_category_errors(client: TestClient) -> None:
    assert delete(client, f"/api/categories/{ids(client)['cash']}").status_code == 409
    assert delete(client, "/api/categories/999999").status_code == 404


def test_delete_category_makes_its_transactions_automatic(
    client: TestClient, db_session: Session, seeded: dict[str, int]
) -> None:
    own = client.post("/api/categories", json={"name": "Hobby", "kind": "expense"}).json()["id"]
    by_user = make_tx(db_session, seeded["account"], "u", "REWE")
    by_rule = make_tx(db_session, seeded["account"], "r", "Kiosk")
    set_category(client, by_user, own)
    client.post("/api/category-rules", json={"pattern": "kiosk", "category_id": own})
    assert tx(client, by_rule)["category_id"] == own
    assert delete(client, f"/api/categories/{own}").status_code == 204
    assert client.get("/api/category-rules").json() == []
    assert tx(client, by_user)["category_id"] == ids(client)["groceries"]
    assert tx(client, by_user)["category_source"] == "default"
    assert (tx(client, by_rule)["category_id"], tx(client, by_rule)["category_source"]) == (
        None,
        None,
    )


def test_text_rules(client: TestClient, db_session: Session, shop: dict[str, int]) -> None:
    cats = ids(client)
    r = client.post("/api/category-rules", json={"pattern": " Anna!", "category_id": cats["gifts"]})
    assert r.status_code == 201
    rule = r.json()
    assert rule == {
        "id": rule["id"],
        "match": "text",
        "pattern": "anna",
        "category_id": cats["gifts"],
    }
    assert tx(client, shop["a"])["category_source"] == "rule"
    again = client.post(
        "/api/category-rules", json={"pattern": "ANNA", "category_id": cats["dining"]}
    ).json()
    assert again == rule | {"category_id": cats["dining"]}
    assert client.get("/api/category-rules").json() == [again]
    assert tx(client, shop["a"])["category_id"] == cats["dining"]
    assert delete(client, f"/api/category-rules/{rule['id']}").status_code == 204
    assert client.get("/api/category-rules").json() == []
    assert tx(client, shop["a"])["category_id"] is None


def test_rule_errors(client: TestClient) -> None:
    cash = ids(client)["cash"]
    for body, field in (
        ({"pattern": "?!", "category_id": cash}, "pattern"),
        ({"pattern": "x", "category_id": 999999}, "category_id"),
    ):
        r = client.post("/api/category-rules", json=body)
        assert r.status_code == 422
        assert r.json()["detail"][0]["loc"] == ["body", field]
    r = client.post("/api/category-rules", json={"pattern": "x" * 256, "category_id": cash})
    assert r.status_code == 422
    assert delete(client, "/api/category-rules/999999").status_code == 404


def test_set_category_without_learning(client: TestClient, shop: dict[str, int]) -> None:
    dining = ids(client)["dining"]
    r = set_category(client, shop["a"], dining)
    assert r.json() == {"others_updated": 0}
    assert (tx(client, shop["a"])["category_id"], tx(client, shop["a"])["category_source"]) == (
        dining,
        "user",
    )
    assert tx(client, shop["b"])["category_id"] is None


def test_learning_updates_the_counterparty_but_not_user_rows(
    client: TestClient, shop: dict[str, int]
) -> None:
    cats = ids(client)
    set_category(client, shop["c"], cats["cash"])
    r = set_category(client, shop["a"], cats["dining"], learn=True)
    assert r.json() == {"others_updated": 1}
    assert tx(client, shop["a"])["category_source"] == "user"
    assert (tx(client, shop["b"])["category_id"], tx(client, shop["b"])["category_source"]) == (
        cats["dining"],
        "rule",
    )
    assert tx(client, shop["c"])["category_id"] == cats["cash"]
    # Learning again replaces the rule instead of adding one.
    assert set_category(client, shop["a"], cats["gifts"], learn=True).json() == {
        "others_updated": 1
    }
    [rule] = client.get("/api/category-rules").json()
    assert (rule["match"], rule["pattern"], rule["category_id"]) == (
        "counterparty",
        "anna laden",
        cats["gifts"],
    )


def test_back_to_automatic(client: TestClient, db_session: Session, shop: dict[str, int]) -> None:
    cats = ids(client)
    rewe = make_tx(db_session, shop["account"], "rewe", "REWE")
    set_category(client, rewe, cats["dining"])
    assert set_category(client, rewe, None).json() == {"others_updated": 0}
    assert (tx(client, rewe)["category_id"], tx(client, rewe)["category_source"]) == (
        cats["groceries"],
        "default",
    )


def test_set_category_errors(client: TestClient, shop: dict[str, int]) -> None:
    cash = ids(client)["cash"]
    assert set_category(client, 999999, cash).status_code == 404
    r = set_category(client, shop["a"], 999999)
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["body", "category_id"]
    for tx_id, category_id in ((shop["a"], None), (shop["paypal"], cash)):
        r = set_category(client, tx_id, category_id, learn=True)
        assert r.status_code == 422
        assert r.json()["detail"][0]["loc"] == ["body", "learn"]
    r = client.put(f"/api/transactions/{shop['a']}/category", json={})
    assert r.status_code == 422
    assert tx(client, shop["paypal"])["category_source"] is None
    assert client.get("/api/category-rules").json() == []


def test_transaction_fields_and_filters(
    client: TestClient, db_session: Session, shop: dict[str, int]
) -> None:
    cash = ids(client)["cash"]
    assert tx(client, shop["a"])["learnable"] is True
    assert tx(client, shop["paypal"])["learnable"] is False
    other = Account(
        connection_id=db_session.get_one(Account, shop["account"]).connection_id,
        external_id="a2",
        bank_name="Tagesgeld",
        kind="savings",
        currency="EUR",
    )
    db_session.add(other)
    db_session.flush()
    elsewhere = make_tx(db_session, other.id, "e", "x")
    set_category(client, shop["a"], cash)
    set_category(client, elsewhere, cash)
    recategorize(db_session)

    def get(**params: object) -> tuple[int, set[int]]:
        body = client.get("/api/transactions", params=params).json()
        return body["total"], {i["id"] for i in body["items"]}

    assert get(category_id=cash) == (2, {shop["a"], elsewhere})
    assert get(category_id=cash, account_id=other.id) == (1, {elsewhere})
    assert get(category_id=cash, limit=1)[0] == 2
    total, found = get(uncategorized="true", account_id=shop["account"])
    assert total == 6  # 3 from `seeded`, b, c, paypal
    assert shop["a"] not in found
    assert get(uncategorized="true", account_id=other.id) == (0, set())
    assert get(uncategorized="false")[0] == 8
