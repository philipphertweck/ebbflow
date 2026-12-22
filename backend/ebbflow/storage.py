from dataclasses import asdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ebbflow.categorize import lock
from ebbflow.domain import AccountInfo, PositionRow, TransactionRow
from ebbflow.models.banking import (
    Account,
    BalanceSnapshot,
    Position,
    Transaction,
    TransactionSplit,
)

FIRST_SYNC_DAYS = 365
RESYNC_OVERLAP_DAYS = 14
CHUNK_SIZE = 1000  # 12 params/row; keeps each INSERT far below the 65535 bind limit


def upsert_account(session: Session, connection_id: int, info: AccountInfo) -> Account:
    account = session.scalars(
        select(Account).where(
            Account.connection_id == connection_id, Account.external_id == info.external_id
        )
    ).one_or_none()
    if account is None:
        account = Account(connection_id=connection_id, external_id=info.external_id)
        account.kind = info.kind.value
        account.kind_set_by_user = False
        session.add(account)
    elif not account.kind_set_by_user:
        account.kind = info.kind.value
    account.bank_name = info.bank_name
    account.currency = info.currency
    if info.iban:  # an answer without it keeps the known one
        account.iban = info.iban
    account.balance_available = info.supports_balance
    account.transactions_available = info.supports_transactions
    session.flush()
    return account


def store_balance(session: Session, account_id: int, day: date, amount: Decimal) -> None:
    stmt = insert(BalanceSnapshot).values(account_id=account_id, date=day, balance=amount)
    session.execute(
        stmt.on_conflict_do_update(
            index_elements=["account_id", "date"], set_={"balance": stmt.excluded.balance}
        )
    )


def store_transactions(
    session: Session, account_id: int, keyed_rows: list[tuple[str, TransactionRow]]
) -> int:
    if not keyed_rows:
        return 0
    values = [
        {
            "account_id": account_id,
            "external_key": key,
            "booking_date": row.booking_date,
            "value_date": row.value_date,
            "amount": row.amount,
            "currency": row.currency,
            "counterparty_name": row.counterparty_name,
            "counterparty_iban": row.counterparty_iban,
            "purpose": row.purpose,
            "raw": row.raw,
            "category_hint": row.category_hint,
            "tax": row.tax,
        }
        for key, row in keyed_rows
    ]
    inserted = 0
    for i in range(0, len(values), CHUNK_SIZE):
        stmt = (
            insert(Transaction)
            .values(values[i : i + CHUNK_SIZE])
            .on_conflict_do_nothing(index_elements=["account_id", "external_key"])
            .returning(Transaction.id)
        )
        inserted += len(session.execute(stmt).all())
    return inserted


def correct_transactions(
    session: Session, account_id: int, keyed_rows: list[tuple[str, TransactionRow]]
) -> tuple[int, int]:
    """Takes over the bank's later changes to rows with a known id; does not commit.

    Only for banks whose `raw["id"]` is unique. Runs before the insert: the new key of a moved
    row keeps it from being stored twice. Returns corrected rows and removed splits.
    """
    incoming = {row.raw["id"]: (key, row) for key, row in keyed_rows}
    if not incoming:
        return 0, 0
    lock(session)
    # By id from the raw data: the key holds the day and is hashed when long.
    stored = session.scalars(
        select(Transaction)
        .where(
            Transaction.account_id == account_id,
            Transaction.raw["id"].astext.in_(list(incoming)),
        )
        .order_by(Transaction.id)
        .with_for_update()
    ).all()
    targets: dict[str, Transaction] = {}
    for old in stored:
        # An earlier change of day may have left two rows: the one with the new key wins,
        # otherwise the newest, so that no key is taken twice.
        key = incoming[old.raw["id"]][0]
        current = targets.get(old.raw["id"])
        if current is None or current.external_key != key:
            targets[old.raw["id"]] = old

    corrected = 0
    resized: list[int] = []
    for bank_id, t in targets.items():
        key, row = incoming[bank_id]
        iban, purpose = row.counterparty_iban, row.purpose
        if row.details_missing or (iban is None and t.counterparty_iban is not None):
            iban, purpose = t.counterparty_iban, t.purpose  # never lose what was known
        visible = {
            "booking_date": row.booking_date,
            "value_date": row.value_date,
            "amount": row.amount,
            "currency": row.currency,
            "counterparty_name": row.counterparty_name,
            "counterparty_iban": iban,
            "purpose": purpose,
        }
        if row.tax is not None:  # an unknown tax never replaces a known one
            visible["tax"] = row.tax
        if t.amount != row.amount:
            resized.append(t.id)
        corrected += any(getattr(t, name) != value for name, value in visible.items())
        for name, value in visible.items():
            setattr(t, name, value)
        # Not counted: the user sees nothing of these.
        t.external_key, t.raw, t.category_hint = key, row.raw, row.category_hint
    session.flush()
    removed = session.scalars(
        delete(TransactionSplit)
        .where(TransactionSplit.transaction_id.in_(resized))
        .returning(TransactionSplit.transaction_id)
    ).all()
    return corrected, len(set(removed))


def replace_positions(session: Session, account_id: int, rows: list[PositionRow]) -> None:
    session.execute(delete(Position).where(Position.account_id == account_id))
    session.add_all(Position(account_id=account_id, **asdict(row)) for row in rows)


def since_for(session: Session, account_id: int | None, today: date) -> date:
    latest = None
    if account_id is not None:
        latest = session.scalar(
            select(func.max(Transaction.booking_date)).where(Transaction.account_id == account_id)
        )
    floor = today - timedelta(days=FIRST_SYNC_DAYS)  # banks keep ~a year; don't ask for more
    if latest is None:
        return floor
    return max(latest - timedelta(days=RESYNC_OVERLAP_DAYS), floor)
