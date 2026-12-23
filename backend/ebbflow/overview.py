"""Sums and balance curves for the overview."""

from bisect import bisect_right
from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from itertools import accumulate
from operator import itemgetter

from sqlalchemy import ColumnElement, and_, case, func, select
from sqlalchemy.orm import Session

from ebbflow.models.banking import (
    Account,
    BalanceSnapshot,
    Category,
    Transaction,
    TransactionSplit,
)

ZERO = Decimal("0.00")


def _side(amount: ColumnElement[Decimal]) -> ColumnElement[str]:
    return case(
        (Category.kind.in_(("expense", "income")), Category.kind),
        (and_(Category.id.is_(None), amount < 0), "expense"),
        (and_(Category.id.is_(None), amount > 0), "income"),
    )


# "expense", "income" or NULL (transfers, uncategorized zero amounts).
# Needs an outer join of Category on Transaction.category_id.
SIDE = _side(Transaction.__table__.c.amount)

# What counts per category: the parts of a split transaction, otherwise the transaction itself.
LINES = (
    select(
        Transaction.id.label("transaction_id"),
        Transaction.account_id,
        Transaction.booking_date,
        case(
            (TransactionSplit.id.is_(None), Transaction.category_id),
            else_=TransactionSplit.category_id,
        ).label("category_id"),
        func.coalesce(TransactionSplit.amount, Transaction.amount).label("amount"),
    )
    .outerjoin(TransactionSplit, TransactionSplit.transaction_id == Transaction.id)
    .subquery("line")
)
_LINE_SIDE = _side(LINES.c.amount)


@dataclass(frozen=True)
class Scope:
    """The accounts of one view; there is no currency conversion."""

    currency: str
    other_currencies: list[str]
    account_ids: list[int]


@dataclass(frozen=True)
class Month:
    month: str  # YYYY-MM
    income: Decimal
    expenses: Decimal
    net: Decimal


@dataclass(frozen=True)
class CategoryTotal:
    category_id: int | None
    side: str
    total: Decimal
    count: int


@dataclass(frozen=True)
class BalancePoint:
    date: date
    balance: Decimal


def select_accounts(session: Session, account: Account | None = None) -> Scope:
    """The given account, or all accounts of the main currency."""
    if account is not None:
        return Scope(account.currency, [], [account.id])
    rows = session.execute(select(Account.id, Account.currency)).all()
    currencies = sorted({currency for _, currency in rows})
    main = "EUR" if "EUR" in currencies or not currencies else currencies[0]
    return Scope(
        main,
        [c for c in currencies if c != main],
        [account_id for account_id, currency in rows if currency == main],
    )


def monthly_totals(
    session: Session, account_ids: list[int], today: date, months: int
) -> list[Month]:
    """Oldest first, the month of `today` last."""
    current = today.year * 12 + today.month - 1
    firsts = [date(i // 12, i % 12 + 1, 1) for i in range(current - months + 1, current + 1)]
    month = func.to_char(LINES.c.booking_date, "YYYY-MM").label("month")
    rows = session.execute(
        select(month, _LINE_SIDE.label("side"), func.sum(LINES.c.amount))
        .outerjoin(Category, Category.id == LINES.c.category_id)
        .where(
            LINES.c.account_id.in_(account_ids),
            LINES.c.booking_date.between(firsts[0], _last_day(today)),
            _LINE_SIDE.is_not(None),
        )
        .group_by("month", "side")
    )
    sums = {(m, side): amount for m, side, amount in rows}
    result = []
    for first in firsts:
        key = f"{first:%Y-%m}"
        income = sums.get((key, "income"), ZERO)
        expenses = -sums.get((key, "expense"), ZERO)
        result.append(Month(key, income, expenses, income - expenses))
    return result


def category_totals(session: Session, account_ids: list[int], month: date) -> list[CategoryTotal]:
    """Totals of the month containing `month`, largest first."""
    rows = session.execute(
        select(
            LINES.c.category_id,
            _LINE_SIDE.label("side"),
            func.sum(LINES.c.amount),
            func.count(LINES.c.transaction_id.distinct()),
        )
        .outerjoin(Category, Category.id == LINES.c.category_id)
        .where(
            LINES.c.account_id.in_(account_ids),
            LINES.c.booking_date.between(month.replace(day=1), _last_day(month)),
            _LINE_SIDE.is_not(None),
        )
        .group_by(LINES.c.category_id, "side")
        .order_by(LINES.c.category_id, "side")
    )
    totals = [
        CategoryTotal(category_id, side, -amount if side == "expense" else amount, count)
        for category_id, side, amount, count in rows
    ]
    return sorted(totals, key=lambda t: t.total, reverse=True)


def balance_history(
    session: Session, account_ids: list[int], today: date, days: int
) -> tuple[list[BalancePoint], date | None]:
    """End-of-day total of the accounts for the last `days` days, and since when it is complete.

    Accounts without any balance snapshot are left out.
    """
    daily: defaultdict[int, list[tuple[date, Decimal]]] = defaultdict(list)
    for account_id, day, amount in session.execute(
        select(Transaction.account_id, Transaction.booking_date, func.sum(Transaction.amount))
        .where(Transaction.account_id.in_(account_ids))
        .group_by(Transaction.account_id, Transaction.booking_date)
        .order_by(Transaction.booking_date)
    ):
        daily[account_id].append((day, amount))
    snapshots: defaultdict[int, list[tuple[date, Decimal]]] = defaultdict(list)
    for account_id, day, balance in session.execute(
        select(BalanceSnapshot.account_id, BalanceSnapshot.date, BalanceSnapshot.balance)
        .where(BalanceSnapshot.account_id.in_(account_ids))
        .order_by(BalanceSnapshot.date)
    ):
        snapshots[account_id].append((day, balance))

    dates = [today - timedelta(days=i) for i in reversed(range(days))]
    totals = [ZERO] * days
    first_known: list[date] = []
    for account_id, snaps in snapshots.items():
        moves = daily.get(account_id)
        if moves:
            days_booked = [day for day, _ in moves]
            running = list(zip(days_booked, accumulate(amount for _, amount in moves)))
            # The latest snapshot fixes the level; the running sum gives the shape.
            snap_day, balance = snaps[-1]
            offset = balance - _value_on(running, snap_day, ZERO)
            values = [offset + _value_on(running, d, ZERO) for d in dates]
            first_known.append(days_booked[0])
        else:
            values = [_value_on(snaps, d, snaps[0][1]) for d in dates]
            first_known.append(snaps[0][0])
        totals = [total + value for total, value in zip(totals, values)]
    points = [BalancePoint(d, total) for d, total in zip(dates, totals)]
    return points, max(first_known, default=None)


def _value_on(steps: list[tuple[date, Decimal]], day: date, before: Decimal) -> Decimal:
    i = bisect_right(steps, day, key=itemgetter(0))
    return steps[i - 1][1] if i else before


def _last_day(day: date) -> date:
    return day.replace(day=monthrange(day.year, day.month)[1])
