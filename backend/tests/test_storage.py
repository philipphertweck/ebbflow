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


def test_repeated_reference_survives_a_moving_sync_window(db_session: Session) -> None:
    account = upsert_account(db_session, make_connection(db_session).id, info())
    days = [date(2026, 11, 1), date(2026, 11, 10), date(2026, 11, 20), date(2026, 11, 28)]
    rows = [replace(row(d), bank_id="R") for d in days]
    store_transactions(db_session, account.id, assign_keys(rows[:3]))
    store_transactions(db_session, account.id, assign_keys(rows[1:]))  # window moved on
    stored = set(db_session.scalars(select(Transaction.booking_date)).all())
    assert stored == set(days)
