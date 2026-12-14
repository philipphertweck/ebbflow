from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from ebbflow.models.banking import Account, Transaction


def test_amounts_are_strings(client: TestClient, seeded: dict[str, int]) -> None:
    items = client.get("/api/transactions").json()["items"]
    assert items[-1]["amount"] == "-23.40"
    assert items[-1]["account_name"] == "Girokonto"


def test_newest_first_with_id_tiebreak_and_total(
    client: TestClient, seeded: dict[str, int]
) -> None:
    body = client.get("/api/transactions").json()
    assert body["total"] == 3
    assert [i["purpose"] for i in body["items"]] == ["p2", "p1", "p0"]


def test_paging_and_account_filter(client: TestClient, seeded: dict[str, int]) -> None:
    body = client.get("/api/transactions", params={"limit": 1, "offset": 1}).json()
    assert [i["purpose"] for i in body["items"]] == ["p1"]
    assert body["total"] == 3
    other = client.get("/api/transactions", params={"account_id": seeded["account"] + 1}).json()
    assert other == {"items": [], "total": 0}


def test_limit_bounds_422(client: TestClient) -> None:
    for params in ({"limit": 0}, {"limit": 201}, {"offset": -1}):
        assert client.get("/api/transactions", params=params).status_code == 422


def test_account_filter_covers_only_that_account(
    client: TestClient, db_session: Session, seeded: dict[str, int]
) -> None:
    other = Account(
        connection_id=seeded["connection"],
        external_id="a2",
        bank_name="Tagesgeld",
        kind="savings",
        currency="EUR",
    )
    db_session.add(other)
    db_session.flush()
    db_session.add(
        Transaction(
            account_id=other.id,
            external_key="z",
            booking_date=date(2026, 12, 9),
            amount=Decimal("1.00"),
            currency="EUR",
            raw={},
        )
    )
    db_session.flush()
    body = client.get("/api/transactions", params={"account_id": other.id}).json()
    assert body["total"] == 1
    assert [i["account_id"] for i in body["items"]] == [other.id]
    assert (
        client.get("/api/transactions", params={"account_id": seeded["account"]}).json()["total"]
        == 3
    )
