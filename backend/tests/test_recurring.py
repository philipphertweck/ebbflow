import random
from datetime import date, timedelta
from decimal import Decimal
from itertools import count

import pytest

from ebbflow.recurring import Booking, Series, detect

TODAY = date(2026, 12, 21)
_IDS = count(1)


def booking(day: str | date, amount: str, name: str | None = "Acme", account: int = 1) -> Booking:
    day = date.fromisoformat(day) if isinstance(day, str) else day
    return Booking(next(_IDS), account, day, Decimal(amount), name)


def every(gap: int, n: int, amount: str = "-10.00", last: date = TODAY) -> list[Booking]:
    return [booking(last - timedelta(days=gap * i), amount) for i in reversed(range(n))]


def at(days: str, amount: str = "-10.00", name: str = "Acme") -> list[Booking]:
    return [booking(d, amount, name) for d in days.split()]


def one(bookings: list[Booking], today: date = TODAY) -> Series:
    (series,) = detect(bookings, today)
    return series


@pytest.mark.parametrize(
    "interval,low,high,n",
    [
        ("weekly", 6, 8, 4),
        ("monthly", 25, 36, 3),
        ("quarterly", 80, 100, 3),
        ("half_yearly", 170, 195, 2),
        ("yearly", 350, 380, 2),
    ],
)
def test_interval_borders_and_minimum(interval: str, low: int, high: int, n: int) -> None:
    for gap in (low, high):
        assert one(every(gap, n)).interval == interval
    for gap in (low - 1, high + 1):
        assert detect(every(gap, n), TODAY) == []
    assert detect(every(low, n - 1), TODAY) == []


def test_eighty_percent_of_gaps_and_the_latest_must_fit() -> None:
    def gaps(*values: int) -> list[Booking]:
        days = [TODAY]
        for gap in reversed(values):
            days.append(days[-1] - timedelta(days=gap))
        return [booking(d, "-10.00") for d in days]

    assert one(gaps(30, 60, 30, 30, 30)).count == 6  # 4 of 5
    assert detect(gaps(30, 60, 60, 30, 30), TODAY) == []  # 3 of 5
    assert detect(gaps(30, 30, 30, 30, 60), TODAY) == []  # the latest does not


def test_two_contracts_of_one_counterparty() -> None:
    days = "2026-09-01 2026-10-01 2026-11-01 2026-12-01"
    found = detect(at(days, "-20.00") + at(days, "-55.00"), TODAY)
    assert [(s.amount, s.count) for s in found] == [(Decimal("-55.00"), 4), (Decimal("-20.00"), 4)]
    # The same price twice on the same day is two contracts too.
    twins = detect(at(days) + at(days), TODAY)
    assert [s.count for s in twins] == [4, 4]


def test_varying_bill_is_one_series_with_the_median_amount() -> None:
    bills = [
        booking(f"2026-{month:02d}-18", amount)
        for month, amount in zip(range(7, 13), ("-55", "-90", "-60", "-85", "-58", "-83"))
    ]
    series = one(bills)
    assert (series.interval, series.count, series.amount) == ("monthly", 6, Decimal(-83))
    assert series.booking_ids == {b.id for b in bills}


def test_varying_amounts_only_monthly_and_quarterly() -> None:
    for gap, n in ((7, 6), (182, 3), (365, 3)):
        varying = [
            booking(TODAY - timedelta(days=gap * i), str(-10 * (i + 1) ** 2)) for i in range(n)
        ]
        assert detect(varying, TODAY) == []


def test_old_stretch_of_similar_bills_does_not_hide_a_varying_one() -> None:
    amounts = ("-60", "-61", "-62", "-90", "-45", "-120", "-70", "-100", "-50", "-85")
    bills = [booking(f"2026-{m:02d}-18", a) for m, a in zip(range(3, 13), amounts)]
    assert one(bills).count == 10


def test_price_increase_stays_one_series() -> None:
    bookings = at("2026-08-12 2026-09-12 2026-10-12", "-12.99")
    bookings += at("2026-11-12 2026-12-12", "-13.99")
    series = one(bookings)
    assert (series.amount, series.count) == (Decimal("-13.99"), 5)


def test_payment_service_is_grouped_by_exact_amount() -> None:
    days = "2026-10-05 2026-11-05 2026-12-05"
    paypal = at(days, "-9.99", "PayPal Europe") + at(days, "-10.20", "PayPal Europe")
    assert [s.amount for s in detect(paypal, TODAY)] == [Decimal("-10.20"), Decimal("-9.99")]
    varying = [
        booking(d, a, "PayPal Europe") for d, a in zip(days.split(), ("-9.99", "-10.20", "-10.40"))
    ]
    assert detect(varying, TODAY) == []


def test_ended_series_and_grace() -> None:
    bookings = at("2026-08-09 2026-09-09 2026-10-09 2026-11-09")
    assert one(bookings, date(2026, 12, 21)).next_date == date(2026, 12, 9)  # 12 days overdue
    assert detect(bookings, date(2026, 12, 22)) == []
    weekly = every(7, 4, last=date(2026, 12, 10))
    assert one(weekly, date(2026, 12, 21)).next_date == date(2026, 12, 17)
    assert detect(weekly, date(2026, 12, 22)) == []
    yearly = at("2024-11-21 2025-11-21")
    assert one(yearly, date(2026, 12, 21)).interval == "yearly"
    assert detect(yearly, date(2026, 12, 22)) == []


def test_day_is_clamped_to_short_months() -> None:
    series = one(at("2026-10-31 2026-11-30 2026-12-31"), date(2027, 1, 5))
    assert series.next_date == date(2027, 1, 31)
    dates = series.dates()
    assert [next(dates) for _ in range(3)] == [
        date(2027, 1, 31),
        date(2027, 2, 28),
        date(2027, 3, 31),
    ]


@pytest.mark.parametrize(
    "days,expected",
    [
        # January's rent, paid early: February is next, not January again.
        ("2026-10-01 2026-11-02 2026-12-01 2026-12-30", date(2027, 2, 1)),
        # December's, paid late in the month before and early in its own.
        ("2026-09-30 2026-11-02 2026-12-01", date(2027, 1, 1)),
        ("2026-12-30 2027-01-29 2027-02-27", date(2027, 3, 27)),
        ("2026-10-30 2026-11-30 2026-12-30 2027-01-29 2027-02-26", date(2027, 3, 30)),
    ],
)
def test_weekend_shifts_neither_skip_nor_double_a_month(days: str, expected: date) -> None:
    today = date.fromisoformat(days.split()[-1])
    assert one(at(days), today).next_date == expected


def test_direction_split_and_signs() -> None:
    days = "2026-10-05 2026-11-05 2026-12-05"
    found = detect(at(days, "-10.00") + at(days, "10.00"), TODAY)
    assert sorted((s.direction, s.amount) for s in found) == [
        ("in", Decimal("10.00")),
        ("out", Decimal("-10.00")),
    ]


def test_ignored_bookings() -> None:
    days = "2026-10-05 2026-11-05 2026-12-05"
    nameless = [booking(d, "-10.00", None) for d in days.split()]
    zero = at(days, "0.00")
    internal = [
        Booking(next(_IDS), 1, date.fromisoformat(d), Decimal(-1), "x", internal=True)
        for d in days.split()
    ]
    assert detect(nameless + zero + internal, TODAY) == []
    future = at(days) + at("2027-01-05")
    assert one(future).last_date == date(2026, 12, 5)


@pytest.mark.parametrize(
    "gap,n,monthly",
    [(7, 4, "-43.33"), (30, 3, "-10.00"), (91, 3, "-3.33"), (182, 2, "-1.67"), (365, 2, "-0.83")],
)
def test_monthly_amount(gap: int, n: int, monthly: str) -> None:
    assert one(every(gap, n)).monthly_amount == Decimal(monthly)


def test_monthly_amount_rounds_half_up() -> None:
    assert one(every(182, 2, "-0.03")).monthly_amount == Decimal("-0.01")


@pytest.mark.parametrize("per_week", [1, 2, 4])
@pytest.mark.parametrize("seed", range(8))
def test_ordinary_shopping_is_not_recurring(seed: int, per_week: int) -> None:
    rng = random.Random(seed)
    days = (TODAY - timedelta(days=i) for i in range(365))
    bookings = [
        booking(d, str(-Decimal(rng.randint(300, 9000)) / 100), "Supermarkt")
        for d in days
        if rng.random() < per_week / 7
    ]
    assert detect(bookings, TODAY) == []
