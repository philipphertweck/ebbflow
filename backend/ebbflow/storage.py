from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ebbflow.domain import AccountInfo, TransactionRow
from ebbflow.models.banking import Account, BalanceSnapshot, Transaction

FIRST_SYNC_DAYS = 365
RESYNC_OVERLAP_DAYS = 14
CHUNK_SIZE = 1000  # 10 params/row; keeps each INSERT far below the 65535 bind limit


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
