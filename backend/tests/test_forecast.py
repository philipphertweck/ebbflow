from datetime import date, timedelta
from decimal import Decimal
from itertools import count

from ebbflow.forecast import everyday_spending, project
from ebbflow.recurring import Booking, Series, detect

TODAY = date(2026, 12, 21)
_IDS = count(1)


def spend(days_ago: int, amount: str, expense: bool = True, internal: bool = False) -> Booking:
    day = TODAY - timedelta(days=days_ago)
    return Booking(next(_IDS), 1, day, Decimal(amount), "Shop", None, expense, internal)


def monthly(days: str, amount: str) -> Series:
    bookings = [
        Booking(next(_IDS), 1, date.fromisoformat(d), Decimal(amount), "Acme") for d in days.split()
    ]
    (series,) = detect(bookings, TODAY)
    return series


def test_median_block_ignores_an_outlier() -> None:
    bookings = [spend(0, "-300.00"), spend(30, "-5000.00"), spend(89, "-600.00")]
    assert everyday_spending(bookings, [], TODAY) == (Decimal("20.00"), True)


def test_only_full_blocks_count() -> None:
    month = [spend(0, "-60.00"), spend(29, "-30.00")]
    assert everyday_spending(month, [], TODAY) == (Decimal("3.00"), True)
    assert everyday_spending([spend(0, "-60.00"), spend(28, "-30.00")], [], TODAY) == (
        Decimal(0),
        False,
    )
    assert everyday_spending([], [], TODAY) == (Decimal(0), False)
    # 59 days: the older, partial block is left out.
    partial = month + [spend(58, "-999.00")]
    assert everyday_spending(partial, [], TODAY)[0] == Decimal("3.00")


def test_everyday_counts_only_unplanned_spending() -> None:
    rent = monthly("2026-10-01 2026-11-01 2026-12-01", "-800.00")
    planned = [
        Booking(i, 1, TODAY - timedelta(days=20), Decimal("-800.00"), "Acme", expense=True)
        for i in rent.booking_ids
    ]
    bookings = planned + [
        spend(29, "-90.00"),
        spend(1, "30.00"),  # refund
        spend(2, "1000.00", expense=False),  # income
        spend(3, "-500.00", expense=False),  # transfer
        spend(4, "-400.00", internal=True),
    ]
    assert everyday_spending(bookings, [rent], TODAY)[0] == Decimal("2.00")
    assert everyday_spending([spend(29, "5.00")], [], TODAY)[0] == 0  # never negative


def test_points_payments_and_year_change() -> None:
    rent = monthly("2026-10-01 2026-11-01 2026-12-01", "-800.00")
    end = date(2027, 3, 31)
    points, upcoming = project(Decimal("5000.00"), [rent], Decimal("10.01"), TODAY, end)
    assert [points[0].date, points[-1].date, len(points)] == [TODAY, end, 101]
    balance = {p.date: p.balance for p in points}
    assert balance[TODAY] == Decimal("5000.00")
    assert balance[date(2026, 12, 31)] == Decimal("4899.90")
    assert balance[date(2027, 1, 1)] == Decimal("4089.89")
    assert balance[end] == Decimal("5000.00") - 100 * Decimal("10.01") - 3 * 800
    assert [(u.date, u.amount) for u in upcoming] == [(date(2027, 1, 1), Decimal("-800.00"))]


def test_overdue_and_due_today() -> None:
    late = monthly("2026-09-15 2026-10-15 2026-11-15", "-50.00")
    due = monthly("2026-09-21 2026-10-21 2026-11-21", "-7.00")
    points, upcoming = project(Decimal("100.00"), [late, due], Decimal(0), TODAY, date(2027, 1, 31))
    assert [p.balance for p in points[:2]] == [Decimal("100.00"), Decimal("43.00")]
    assert [(u.date, u.amount) for u in upcoming] == [
        (TODAY, Decimal("-50.00")),
        (TODAY, Decimal("-7.00")),
        (date(2027, 1, 15), Decimal("-50.00")),
    ]
    assert points[-1].balance == Decimal("-14.00")  # 100 - 2 * (50 + 7)


def test_weekly_repeats_through_the_window() -> None:
    bookings = [
        Booking(next(_IDS), 1, TODAY - timedelta(weeks=i), Decimal("-5.00"), "Acme")
        for i in range(4)
    ]
    points, upcoming = project(
        Decimal("0.00"), detect(bookings, TODAY), Decimal(0), TODAY, TODAY + timedelta(days=14)
    )
    assert points[-1].balance == Decimal("-10.00")
    assert [(u.date - TODAY).days for u in upcoming] == [7, 14, 21, 28]
