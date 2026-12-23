"""Projects the balance of the accounts daily life runs on."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from ebbflow import recurring
from ebbflow.models.banking import Account
from ebbflow.overview import ZERO, BalancePoint, balance_history
from ebbflow.recurring import COVERED_KINDS, Booking, Series, on_day

MONTHS_AHEAD = 3
UPCOMING_DAYS = 30
_BLOCK = 30  # days


@dataclass(frozen=True)
class MonthEnd:
    month: str  # YYYY-MM
    balance: Decimal


@dataclass(frozen=True)
class Upcoming:
    date: date
    name: str
    amount: Decimal
    account_id: int


@dataclass(frozen=True)
class Forecast:
    start_balance: Decimal
    everyday_per_day: Decimal
    enough_history: bool
    points: list[BalancePoint]
    month_ends: list[MonthEnd]
    upcoming: list[Upcoming]


def everyday_spending(
    bookings: list[Booking], series: list[Series], today: date
) -> tuple[Decimal, bool]:
    """Spending per day outside the given series, and whether there is a full month to tell.

    The median of up to three 30-day blocks, so that a one-off purchase does not count.
    """
    first = min((b.date for b in bookings), default=today)
    blocks = min(3, ((today - first).days + 1) // _BLOCK)
    if not blocks:
        return ZERO, False
    planned = {i for s in series for i in s.booking_ids}
    spent = [ZERO] * blocks
    for b in bookings:
        block = (today - b.date).days // _BLOCK
        if b.expense and not b.internal and b.id not in planned and 0 <= block < blocks:
            spent[block] -= b.amount
    per_day = (median(spent) / _BLOCK).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return max(per_day, ZERO), True


def project(
    start: Decimal, series: list[Series], everyday: Decimal, today: date, end: date
) -> tuple[list[BalancePoint], list[Upcoming]]:
    """One point per day from today to `end`, and the payments of the next 30 days."""
    soon = today + timedelta(days=UPCOMING_DAYS)
    tomorrow = today + timedelta(days=1)
    due: defaultdict[date, Decimal] = defaultdict(Decimal)
    upcoming = []
    for s in series:
        for day in s.dates():
            if day > max(end, soon):
                break
            if day <= soon:
                upcoming.append(Upcoming(max(day, today), s.name, s.amount, s.account_id))
            # Today's point is the real balance: what is still due today shows tomorrow.
            due[max(day, tomorrow)] += s.amount
    points = [BalancePoint(today, start)]
    while points[-1].date < end:
        day = points[-1].date + timedelta(days=1)
        points.append(BalancePoint(day, points[-1].balance - everyday + due.get(day, ZERO)))
    return points, sorted(upcoming, key=lambda u: (u.date, u.name, u.account_id, u.amount))


def covered_ids(session: Session, account_ids: list[int]) -> list[int]:
    """Those of the given accounts that daily life runs on."""
    query = select(Account.id).where(Account.id.in_(account_ids), Account.kind.in_(COVERED_KINDS))
    return list(session.scalars(query))


def forecast(session: Session, account_ids: list[int], today: date) -> Forecast:
    """Of those of the given accounts that are of a covered kind."""
    covered = covered_ids(session, account_ids)
    today_points, known_since = balance_history(session, covered, today, 1)
    bookings = recurring.load_bookings(session, covered, today)
    series = [
        s
        for s in recurring.mark_dismissed(session, recurring.detect(bookings, today))
        if not s.dismissed
    ]
    everyday, enough = everyday_spending(bookings, series, today)
    start = today_points[0].balance
    ends = [on_day(today, k, 31) for k in range(MONTHS_AHEAD + 1)]
    points, upcoming = project(start, series, everyday, today, ends[-1])
    balances = {p.date: p.balance for p in points}
    return Forecast(
        start_balance=start,
        everyday_per_day=everyday,
        enough_history=enough and known_since is not None,
        points=points,
        month_ends=[MonthEnd(f"{d:%Y-%m}", balances[d]) for d in ends],
        upcoming=upcoming,
    )
