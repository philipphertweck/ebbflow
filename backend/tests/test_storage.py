from dataclasses import replace
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ebbflow.domain import AccountInfo, AccountKind, TransactionRow
from ebbflow.keys import assign_keys
from ebbflow.models.banking import BalanceSnapshot, Connection, Transaction
from ebbflow.storage import since_for, store_balance, store_transactions, upsert_account


def make_connection(session: Session) -> Connection:
    conn = Connection(connector_id="dkb", label="Test", fields={})
    session.add(conn)
    session.flush()
    return conn


def info(bank_name: str = "Girokonto", kind: AccountKind = AccountKind.CURRENT) -> AccountInfo:
    return AccountInfo("ext-1", bank_name, kind, "EUR", True, True)


def row(day: date = date(2026, 12, 1), amount: str = "-1.00") -> TransactionRow:
    return TransactionRow(day, None, Decimal(amount), "EUR", None, None, "p", {})


def test_upsert_keeps_user_name_and_kind(db_session: Session) -> None:
    conn = make_connection(db_session)
    account = upsert_account(db_session, conn.id, info())
    assert account.id is not None
    account.display_name = "Shared account"
    account.kind = "savings"
    account.kind_set_by_user = True
    again = upsert_account(db_session, conn.id, info("Girokonto 2", AccountKind.CURRENT))
    assert again.id == account.id
    assert again.display_name == "Shared account"
    assert again.kind == "savings"
    assert again.bank_name == "Girokonto 2"


def test_upsert_updates_kind_while_not_user_set(db_session: Session) -> None:
    conn = make_connection(db_session)
    upsert_account(db_session, conn.id, info(kind=AccountKind.OTHER))
    again = upsert_account(db_session, conn.id, info(kind=AccountKind.CREDIT_CARD))
    assert again.kind == "credit_card"


def test_store_balance_replaces_same_day(db_session: Session) -> None:
    account = upsert_account(db_session, make_connection(db_session).id, info())
    store_balance(db_session, account.id, date(2026, 12, 1), Decimal("100.00"))
    store_balance(db_session, account.id, date(2026, 12, 1), Decimal("120.50"))
    rows = db_session.scalars(select(BalanceSnapshot)).all()
    assert [r.balance for r in rows] == [Decimal("120.50")]


def test_store_transactions_skips_existing_keys(db_session: Session) -> None:
    account = upsert_account(db_session, make_connection(db_session).id, info())
    keyed = [(f"k{i}", row(amount=f"-{i}.00")) for i in range(3)]
    assert store_transactions(db_session, account.id, keyed) == 3
    assert store_transactions(db_session, account.id, keyed) == 0
    assert db_session.scalar(select(func.count()).select_from(Transaction)) == 3


def test_since_for(db_session: Session) -> None:
    today = date(2026, 12, 13)
    account = upsert_account(db_session, make_connection(db_session).id, info())
    assert since_for(db_session, None, today) == date(2025, 12, 13)
    assert since_for(db_session, account.id, today) == date(2025, 12, 13)
    store_transactions(db_session, account.id, [("k", row(date(2026, 12, 1)))])
    assert since_for(db_session, account.id, today) == date(2026, 11, 17)


def test_store_transactions_chunks_large_batches(db_session: Session) -> None:
    account = upsert_account(db_session, make_connection(db_session).id, info())
    keyed = [(f"k{i}", row()) for i in range(2500)]
    assert store_transactions(db_session, account.id, keyed) == 2500
    assert store_transactions(db_session, account.id, keyed) == 0


def test_since_for_dormant_account_is_clamped_to_a_year(db_session: Session) -> None:
    today = date(2026, 12, 13)
    account = upsert_account(db_session, make_connection(db_session).id, info())
    store_transactions(db_session, account.id, [("k", row(date(2024, 3, 1)))])
    assert since_for(db_session, account.id, today) == date(2025, 12, 13)


def _stored(session: Session) -> list[tuple[date, str]]:
    q = select(Transaction.booking_date, Transaction.external_key).order_by(
        Transaction.booking_date, Transaction.external_key
    )
    return [(d, k) for d, k in session.execute(q).all()]


def test_same_reference_on_two_dates_survives_later_windows(db_session: Session) -> None:
    account = upsert_account(db_session, make_connection(db_session).id, info())
    d1, d2 = date(2026, 11, 1), date(2026, 11, 10)
    rows = [replace(row(d), bank_id="R") for d in (d1, d2)]
    assert store_transactions(db_session, account.id, assign_keys(rows)) == 2
    assert store_transactions(db_session, account.id, assign_keys(rows[1:])) == 0  # window moved
    assert len(_stored(db_session)) == 2


def test_same_reference_twice_on_one_day_is_stable(db_session: Session) -> None:
    account = upsert_account(db_session, make_connection(db_session).id, info())
    rows = [replace(row(amount=a), bank_id="R") for a in ("-1.00", "-2.00")]
    assert store_transactions(db_session, account.id, assign_keys(rows)) == 2
    assert store_transactions(db_session, account.id, assign_keys(rows)) == 0


def test_reference_reused_months_apart_is_stored_each_time(db_session: Session) -> None:
    account = upsert_account(db_session, make_connection(db_session).id, info())
    for d in (date(2026, 3, 1), date(2026, 9, 1)):  # each sync sees only one of them
        store_transactions(db_session, account.id, assign_keys([replace(row(d), bank_id="R")]))
    assert len(_stored(db_session)) == 2


def test_overlong_reference_is_hashed_stored_and_stable(db_session: Session) -> None:
    account = upsert_account(db_session, make_connection(db_session).id, info())
    rows = [replace(row(), bank_id="R" * 60)]
    assert store_transactions(db_session, account.id, assign_keys(rows)) == 1
    assert store_transactions(db_session, account.id, assign_keys(rows)) == 0
    assert len(_stored(db_session)[0][1]) <= 64
