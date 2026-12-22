"""Later changes by Trade Republic are taken over; the user's additions stay."""

import threading
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.domain import AccountInfo, AccountKind, TransactionRow
from ebbflow.keys import assign_keys
from ebbflow.main import create_app
from ebbflow.models.banking import (
    Connection,
    SyncRun,
    Transaction,
    TransactionSplit,
)
from ebbflow.storage import correct_transactions
from ebbflow.sync.sink import DbSink
from tests.conftest import log_in
from tests.trade_republic.events import details, event
from tests.trade_republic.test_connector import OTHER, FakeSession, run

Sessions = sessionmaker[Session]


def sync(sf: Sessions, fake: FakeSession, items: list[dict[str, Any]], conn: int | None) -> SyncRun:
    fake.pages, fake.asked = [(items, None)], []
    result = run(sf, fake, conn)
    assert result.status == "done", result.error
    return result


def stored(sf: Sessions) -> list[Transaction]:
    with sf() as s:
        return list(s.scalars(select(Transaction).order_by(Transaction.id)))


def parts(sf: Sessions) -> list[Decimal]:
    with sf() as s:
        return list(s.scalars(select(TransactionSplit.amount).order_by(TransactionSplit.id)))


def add_user_data(sf: Sessions) -> None:
    with sf() as s:
        t = s.scalars(select(Transaction)).one()
        t.note, t.tags = "mine", ["trip"]
        t.category_id, t.category_source = None, "user"
        s.add_all(
            TransactionSplit(transaction_id=t.id, amount=Decimal(a)) for a in ("-4.00", "-0.50")
        )
        s.commit()


@pytest.mark.parametrize("event_id", ["e1", "a|b%c_d", "x" * 80, "y|2026-12-10|0"])
def test_day_and_text_change_one_row(committed_db: Sessions, event_id: str) -> None:
    fake = FakeSession()
    first = sync(committed_db, fake, [event(event_id)], None)
    conn = first.connection_id
    add_user_data(committed_db)
    old = stored(committed_db)[0]

    same = sync(committed_db, fake, [event(event_id)], conn)
    assert "corrected" not in (same.message or "")

    moved = event(event_id, title="New Name", timestamp="2026-12-12T10:00:00.000+0000")
    result = sync(committed_db, fake, [moved], conn)
    assert "0 new transactions, 1 corrected transaction" in (result.message or "")
    assert "split" not in (result.message or "")
    [new] = stored(committed_db)
    assert (new.id, new.booking_date, new.counterparty_name) == (
        old.id,
        date(2026, 12, 12),
        "New Name",
    )
    assert new.external_key != old.external_key
    assert new.raw["title"] == "New Name"
    assert (new.note, new.tags, new.category_source) == ("mine", ["trip"], "user")
    assert parts(committed_db) == [Decimal("-4.00"), Decimal("-0.50")]

    again = sync(committed_db, fake, [moved], conn)
    assert "0 new transactions" in (again.message or "")
    assert "corrected" not in (again.message or "")


def test_new_amount_removes_the_split(committed_db: Sessions) -> None:
    fake = FakeSession()
    conn = sync(committed_db, fake, [event()], None).connection_id
    add_user_data(committed_db)
    result = sync(committed_db, fake, [event(amount=-7)], conn)
    assert "1 corrected transaction, 1 split removed (amount changed)" in (result.message or "")
    [t] = stored(committed_db)
    assert (t.amount, t.note, t.tags) == (Decimal("-7.00"), "mine", ["trip"])
    assert parts(committed_db) == []


def test_two_rows_of_one_id_from_before(committed_db: Sessions) -> None:
    """Before corrections a changed day stored a second row: no key may be taken twice."""
    fake = FakeSession()
    conn = sync(committed_db, fake, [event()], None).connection_id
    [first] = stored(committed_db)
    with committed_db() as s:
        s.add(
            Transaction(
                account_id=first.account_id,
                external_key="e1|2026-12-11|0",
                booking_date=date(2026, 12, 11),
                amount=first.amount,
                currency="EUR",
                raw=first.raw,
            )
        )
        s.commit()
    sync(committed_db, fake, [event()], conn)  # the older row has the key
    sync(committed_db, fake, [event(timestamp="2026-12-11T10:00:00.000+0000")], conn)
    assert [t.external_key for t in stored(committed_db)] == ["e1|2026-12-10|0", "e1|2026-12-11|0"]


def test_missing_details_keep_iban_and_reference(committed_db: Sessions) -> None:
    fake = FakeSession()
    transfer = event("t1", amount=-20, event_type="BANK_TRANSACTION_OUTGOING", title="Max")
    fake.details["t1"] = details(OTHER, "Rent share")
    conn = sync(committed_db, fake, [transfer], None).connection_id
    fake.details = {}
    result = sync(committed_db, fake, [transfer], conn)
    assert "corrected" not in (result.message or "")
    [t] = stored(committed_db)
    assert (t.counterparty_iban, t.purpose) == (OTHER, "Rent share")


def test_other_connectors_stay_as_they_are(db_session: Session) -> None:
    conn = Connection(connector_id="dkb", label="d", fields={})
    db_session.add(conn)
    db_session.flush()
    sink = DbSink(db_session, conn.id)
    sink.account(AccountInfo("a", "Bank", AccountKind.CURRENT, "EUR", True, True))
    for day, amount in ((10, "-1.00"), (11, "-2.00")):
        row = TransactionRow(
            date(2026, 12, day), None, Decimal(amount), "EUR", "X", None, None, {"id": "r"}, "r"
        )
        sink.transactions("a", [row], True)
    rows = db_session.scalars(select(Transaction.amount).order_by(Transaction.id)).all()
    assert rows == [Decimal("-1.00"), Decimal("-2.00")]
    assert "corrected" not in sink.summary()


def test_a_split_waits_for_a_running_correction(committed_db: Sessions) -> None:
    with committed_db() as s:
        conn = Connection(connector_id="trade_republic", label="tr", fields={})
        s.add(conn)
        s.commit()
        sink = DbSink(s, conn.id)
        sink.account(AccountInfo("cash", "TR", AccountKind.CURRENT, "EUR", True, True))

        def row(amount: str) -> TransactionRow:
            return TransactionRow(
                date(2026, 12, 10), None, Decimal(amount), "EUR", "X", None, None, {"id": "r"}, "r"
            )

        sink.transactions("cash", [row("-10.00")], True)
        tx = s.scalars(select(Transaction.id)).one()

    client = TestClient(create_app())
    with committed_db() as s:
        log_in(client, s)
    answers: list[int] = []
    body = {"parts": [{"category_id": None, "amount": "-5.00"}] * 2}
    thread = threading.Thread(
        target=lambda: answers.append(
            client.put(f"/api/transactions/{tx}/splits", json=body).status_code
        )
    )
    with committed_db() as s:
        account = s.scalars(select(Transaction.account_id)).one()
        correct_transactions(s, account, assign_keys([row("-12.00")]))
        thread.start()
        thread.join(0.5)
        assert thread.is_alive()
        s.commit()
    thread.join(10)
    assert answers == [422]
    assert parts(committed_db) == []
