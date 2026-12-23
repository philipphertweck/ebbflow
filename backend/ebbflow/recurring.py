"""Finds contracts and other regular payments; see docs/specs/2026-12-21-m6-forecasts.md."""

from calendar import monthrange
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from itertools import pairwise
from statistics import median

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ebbflow.categorize import counterparty_key, learnable
from ebbflow.domain import AccountKind
from ebbflow.models.banking import Account, Category, RecurringDismissal, Transaction
from ebbflow.overview import SIDE

# Accounts daily life runs on; money moving between them is neither income nor spending.
COVERED_KINDS = (AccountKind.CURRENT, AccountKind.CREDIT_CARD)


@dataclass(frozen=True)
class Interval:
    name: str
    min_gap: int
    max_gap: int
    min_dates: int
    months: int  # 0 = weekly
    grace: int


INTERVALS = {
    i.name: i
    for i in (
        Interval("weekly", 6, 8, 4, 0, 4),
        Interval("monthly", 25, 36, 3, 1, 12),
        Interval("quarterly", 80, 100, 3, 3, 30),
        Interval("half_yearly", 170, 195, 2, 6, 30),
        Interval("yearly", 350, 380, 2, 12, 30),
    )
}
# Only these also accept varying amounts; otherwise ordinary shopping looks regular.
_VARYING = ("monthly", "quarterly")


@dataclass(frozen=True)
class Booking:
    id: int
    account_id: int
    date: date
    amount: Decimal
    name: str | None
    category_id: int | None = None
    expense: bool = False
    internal: bool = False  # money between covered accounts


@dataclass(frozen=True)
class Series:
    account_id: int
    counterparty_key: str
    name: str
    direction: str  # in, out
    interval: str
    amount: Decimal  # signed
    day: int  # expected day of the month
    next_date: date  # before `today` when overdue
    last_date: date
    count: int
    category_id: int | None
    booking_ids: frozenset[int]
    dismissed: bool = False

    @property
    def monthly_amount(self) -> Decimal:
        interval = INTERVALS[self.interval]
        # Multiply before dividing, so the only rounding is the last one.
        exact = self.amount / interval.months if interval.months else self.amount * 52 / 12
        return exact.quantize(Decimal("0.01"), ROUND_HALF_UP)

    def dates(self) -> Iterator[date]:
        """next_date and every one after it, endlessly."""
        months = INTERVALS[self.interval].months
        k = 0
        while True:
            if months:
                yield on_day(self.next_date, k * months, self.day)
            else:
                yield self.next_date + timedelta(weeks=k)
            k += 1


def on_day(month: date, months_later: int, day: int) -> date:
    year, index = divmod(month.year * 12 + month.month - 1 + months_later, 12)
    return date(year, index + 1, min(day, monthrange(year, index + 1)[1]))


def detect(bookings: Iterable[Booking], today: date) -> list[Series]:
    """The active series. Internal, zero, future and nameless bookings are ignored."""
    groups: defaultdict[tuple[int, str, str, Decimal | None], list[Booking]] = defaultdict(list)
    for b in sorted(bookings, key=lambda b: (b.date, b.id)):
        key = counterparty_key(b.name)
        if key is None or not b.amount or b.date > today or b.internal:
            continue
        direction = "in" if b.amount > 0 else "out"
        # A payment service stands for many merchants: only the exact amount tells them apart.
        exact = None if learnable(b.name) else b.amount
        groups[b.account_id, key[:255], direction, exact].append(b)

    found: list[Series] = []
    for (account_id, key, direction, _), group in groups.items():
        series = [
            s
            for similar in _by_amount(group)
            if _stands_out(similar, group)
            and (s := _series(account_id, key, direction, similar, True, today))
        ]
        # An ended series does not count: a few similar bills long ago must not hide the rest.
        if not series and (s := _series(account_id, key, direction, group, False, today)):
            series = [s]
        found += series
    return sorted(found, key=lambda s: (s.next_date, s.name, s.account_id, s.amount))


def _by_amount(group: list[Booking]) -> list[list[Booking]]:
    result: list[list[Booking]] = []
    for b in group:
        near = [
            s
            for s in result
            # Two on one day are two contracts, not one series with a gap of nothing.
            if s[-1].date != b.date
            and abs(b.amount - s[-1].amount)
            <= max(abs(s[-1].amount) * Decimal("0.1"), Decimal("1.00"))
        ]
        if near:
            min(near, key=lambda s: abs(b.amount - s[-1].amount)).append(b)
        else:
            result.append([b])
    return result


def _stands_out(similar: list[Booking], group: list[Booking]) -> bool:
    """Whether these are more than purchases that happen to cost about the same.

    Either the price repeats exactly, or they are most of what was booked in their time.
    """
    if len(similar) < 2:
        return False
    if similar[-1].amount == similar[-2].amount:
        return True
    meanwhile = sum(similar[0].date <= b.date <= similar[-1].date for b in group)
    return 2 * len(similar) >= meanwhile


def _series(
    account_id: int,
    key: str,
    direction: str,
    bookings: list[Booking],
    similar: bool,
    today: date,
) -> Series | None:
    """The bookings (oldest first) as an active series, or None."""
    per_day: dict[date, Decimal] = {}
    for b in bookings:
        per_day[b.date] = per_day.get(b.date, Decimal(0)) + b.amount
    dates = list(per_day)
    gaps = [(b - a).days for a, b in pairwise(dates)]
    for interval in INTERVALS.values():
        if not similar and interval.name not in _VARYING:
            continue
        fits = [interval.min_gap <= gap <= interval.max_gap for gap in gaps]
        if len(dates) >= interval.min_dates and fits[-1] and sum(fits) * 5 >= len(fits) * 4:
            break
    else:
        return None

    last = dates[-1]
    days = Counter(d.day for d in dates)
    top = max(days.values())
    day = min((d for d, n in days.items() if n == top), key=lambda d: (abs(d - last.day), d))
    if interval.months:
        # Weekends move bookings across month ends: take the month whose due day is nearest.
        meant = min(
            (on_day(last, offset, day) for offset in (-1, 0, 1)),
            key=lambda d: abs((d - last).days),
        )
        next_date = on_day(meant, interval.months, day)
    else:
        next_date = last + timedelta(weeks=1)
    if (today - next_date).days > interval.grace:
        return None
    latest = bookings[-1]
    amount = per_day[last] if similar else median(list(per_day.values())[-3:])
    return Series(
        account_id=account_id,
        counterparty_key=key,
        name=latest.name or key,
        direction=direction,
        interval=interval.name,
        amount=amount,
        day=day,
        next_date=next_date,
        last_date=last,
        count=len(dates),
        category_id=latest.category_id,
        booking_ids=frozenset(b.id for b in bookings),
    )


def _iban(value: str | None) -> str:
    return "".join((value or "").split()).upper()


def load_bookings(session: Session, account_ids: list[int], today: date) -> list[Booking]:
    own = {
        _iban(external_id)
        for external_id in session.scalars(
            select(Account.external_id).where(
                Account.id.in_(account_ids), Account.kind.in_(COVERED_KINDS)
            )
        )
    }
    t = Transaction
    rows = session.execute(
        select(
            t.id,
            t.account_id,
            t.booking_date,
            t.amount,
            t.counterparty_name,
            t.counterparty_iban,
            t.category_id,
            func.coalesce(SIDE == "expense", False),
            func.coalesce(Category.key == "card_settlement", False),
        )
        .outerjoin(Category, Category.id == t.category_id)
        .where(t.account_id.in_(account_ids), t.booking_date <= today, t.amount != 0)
    )
    return [
        Booking(
            tx_id,
            account_id,
            day,
            amount,
            name,
            category_id,
            expense,
            settlement or (bool(iban) and _iban(iban) in own),
        )
        for tx_id, account_id, day, amount, name, iban, category_id, expense, settlement in rows
    ]


def mark_dismissed(session: Session, series: list[Series]) -> list[Series]:
    d = RecurringDismissal
    gone = set(session.execute(select(d.account_id, d.counterparty_key, d.direction, d.interval)))
    return [
        replace(s, dismissed=(s.account_id, s.counterparty_key, s.direction, s.interval) in gone)
        for s in series
    ]
