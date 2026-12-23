from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.categorize import recategorize
from ebbflow.domain import AccountInfo, AccountKind, TransactionRow
from ebbflow.main import create_app
from ebbflow.models.banking import Account, Category, CategoryRule, Connection, Transaction
from ebbflow.sync.sink import DbSink


def category_id(session: Session, key: str) -> int:
    return session.scalars(select(Category.id).where(Category.key == key)).one()


def add_account(session: Session, external_id: str = "a1") -> int:
    conn = Connection(connector_id="fake", label="t", fields={})
    session.add(conn)
    session.flush()
    acc = Account(
        connection_id=conn.id,
        external_id=external_id,
        bank_name="Giro",
        kind="current",
        currency="EUR",
    )
    session.add(acc)
    session.flush()
    return acc.id


def add_tx(session: Session, account_id: int, key: str, **kwargs: object) -> Transaction:
    values: dict[str, object] = {"amount": Decimal("-1.00"), "raw": {}} | kwargs
    t = Transaction(
        account_id=account_id,
        external_key=key,
        booking_date=date(2026, 12, 1),
        currency="EUR",
        **values,
    )
    session.add(t)
    session.flush()
    return t


def categories(session: Session) -> dict[str, tuple[int | None, str | None]]:
    q = select(Transaction.external_key, Transaction.category_id, Transaction.category_source)
    return {k: (c, s) for k, c, s in session.execute(q)}


def test_recategorize_is_idempotent_and_leaves_user_rows(db_session: Session) -> None:
    acc = add_account(db_session)
    groceries = category_id(db_session, "groceries")
    dining = category_id(db_session, "dining")
    add_tx(db_session, acc, "auto", counterparty_name="REWE")
    add_tx(db_session, acc, "user", counterparty_name="REWE", category_id=dining,
           category_source="user")  # fmt: skip
    add_tx(db_session, acc, "stale", counterparty_name="?", category_id=dining,
           category_source="rule")  # fmt: skip
    assert recategorize(db_session) == 2
    expected = {"auto": (groceries, "default"), "user": (dining, "user"), "stale": (None, None)}
    assert categories(db_session) == expected
    assert recategorize(db_session) == 0
    assert categories(db_session) == expected


def test_recategorize_uses_stored_rules_and_own_ibans(db_session: Session) -> None:
    acc = add_account(db_session, external_id="DE00000000000000000042")
    dining = category_id(db_session, "dining")
    gifts = category_id(db_session, "gifts")
    db_session.add_all(
        [
            CategoryRule(category_id=dining, match="counterparty", pattern="anna"),
            CategoryRule(category_id=gifts, match="text", pattern="geschenk"),
        ]
    )
    add_tx(db_session, acc, "learned", counterparty_name="Anna 2")
    add_tx(db_session, acc, "text", purpose="Geschenk")
    add_tx(db_session, acc, "own", counterparty_iban="DE00 0000 0000 0000 0000 42")
    recategorize(db_session)
    assert categories(db_session) == {
        "learned": (dining, "rule"),
        "text": (gifts, "rule"),
        "own": (category_id(db_session, "transfer"), "default"),
    }


def test_user_choice_made_while_recomputing_is_not_overwritten(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    dining = category_id(db_session, "dining")
    t = add_tx(db_session, add_account(db_session), "k", counterparty_name="REWE")

    def user_wins(*_: object) -> tuple[int, str]:
        # Stands for a commit that lands between reading the rows and writing them.
        db_session.execute(
            update(Transaction)
            .where(Transaction.id == t.id)
            .values(category_id=dining, category_source="user")
        )
        return category_id(db_session, "groceries"), "default"

    monkeypatch.setattr("ebbflow.categorize.match", user_wins)
    recategorize(db_session)
    assert categories(db_session) == {"k": (dining, "user")}


def test_sink_categorizes_stored_transactions(committed_db: sessionmaker[Session]) -> None:
    with committed_db() as session:
        conn = Connection(connector_id="fake", label="t", fields={})
        session.add(conn)
        session.commit()
        sink = DbSink(session, conn.id)
        sink.account(AccountInfo("a1", "Giro", AccountKind.CURRENT, "EUR", True, True))
        row = TransactionRow(
            date(2026, 12, 1), None, Decimal("-3.00"), "EUR", "REWE", None, None, {}
        )
        sink.transactions("a1", [row], True)
    with committed_db() as session:
        assert list(categories(session).values()) == [
            (category_id(session, "groceries"), "default")
        ]


def test_startup_recategorizes(committed_db: sessionmaker[Session]) -> None:
    with committed_db() as session:
        add_tx(session, add_account(session), "k", counterparty_name="REWE")
        session.commit()
    with TestClient(create_app()):
        pass
    with committed_db() as session:
        assert categories(session)["k"][1] == "default"


def test_startup_survives_failing_recategorize(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def boom(_: object) -> int:
        raise RuntimeError("DE00 secret")

    monkeypatch.setattr("ebbflow.main.recategorize", boom)
    with TestClient(create_app()) as c:
        assert c.app.state.runtime is not None  # type: ignore[attr-defined]
    assert "RuntimeError" in caplog.text
    assert "secret" not in caplog.text
