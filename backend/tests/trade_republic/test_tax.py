"""Reading and keeping the withheld tax; see docs/specs/2026-12-22-m12-depot-tax.md."""

from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.connectors.base import SyncError
from ebbflow.connectors.trade_republic import mapping
from ebbflow.connectors.trade_republic.adapter import NoAnswer
from tests.trade_republic.events import details, event, tax_details
from tests.trade_republic.test_connector import OTHER, TODAY, FakeChallenge, FakeSession, connector
from tests.trade_republic.test_corrections import stored, sync


def dividend(event_id: str = "d1", amount: float = 7.5, title: str = "Demo AG") -> dict[str, Any]:
    return event(event_id, amount, "SSP_CORPORATE_ACTION_INVOICE_CASH", title, "Bardividende")


def sale(event_id: str = "s1", amount: float = 100.0) -> dict[str, Any]:
    return event(event_id, amount, "TRADING_TRADE_EXECUTED", "Demo AG", "Verkaufsorder")


@pytest.mark.parametrize(
    "text, expected",
    [
        ("1,87 €", "1.87"),
        ("1.234,56\xa0€", "1234.56"),
        ("12.345.678,9 €", "12345678.90"),
        ("2 €", "2.00"),
        ("-1,87\u202f€", "-1.87"),
        ("−1,87 €", "-1.87"),
        ("– 1,87 €", "-1.87"),
        ("+ 1,87 €", "1.87"),
        ("-0,00 €", "0.00"),
        ("1,875 €", None),
        ("1,87", None),
        ("1,87 $", None),
        ("1.87 €", None),
        ("1,234.56 €", None),
        ("12.34,56 €", None),
        ("--1,00 €", None),
        ("1.000.000.000.000,00 €", None),
        ("١,00 €", None),
        ("NaN €", None),
        ("frei", None),
        ("", None),
    ],
)
def test_tax_text(text: str, expected: str | None) -> None:
    row = mapping.row(sale(), tax_details(text))
    assert row is not None
    assert str(row.tax) == str(expected)


@pytest.mark.parametrize(
    "item, section, title, text, expected",
    [
        # corporate actions: negative text = withheld
        (dividend(), "Geschäft", "Steuer", "-0,78 €", "0.78"),
        (dividend(), "Geschäft", "Steuer", "0,78 €", "-0.78"),
        # trades and interest: positive text = withheld
        (sale(), "Übersicht", "Steuer", "3,18 €", "3.18"),
        (sale(), "Übersicht", "Steuer", "-3,18 €", "-3.18"),
        (event("i", 6.41, "INTEREST_PAYOUT", "Zinsen"), "Transaktion", "Steuern", "2,45 €", "2.45"),
    ],
)
def test_tax_sign(item: dict[str, Any], section: str, title: str, text: str, expected: str) -> None:
    row = mapping.row(item, tax_details(text, section, title))
    assert row is not None and str(row.tax) == expected


def test_no_tax_row_is_zero_and_unreadable_details_are_unknown() -> None:
    row = mapping.row(sale(), tax_details(None))
    assert row is not None and str(row.tax) == "0.00"
    no_amount = tax_details(None)
    no_amount["sections"][0]["data"][0]["detail"]["text"] = "Ausgeführt"
    empty_text = tax_details("")
    twice = tax_details("1,00 €")
    twice["sections"] += tax_details("2,00 €")["sections"]
    bad: Any
    for bad in (
        None,
        {},
        [],
        "x",
        {"sections": []},
        {"sections": [1]},
        empty_text,
        twice,
        no_amount,
    ):
        row = mapping.row(sale(), bad)
        assert row is not None and row.tax is None, bad


def test_only_income_sales_and_tax_payments_have_a_tax() -> None:
    withheld = tax_details("1,00 €")
    for item in (sale(amount=-100), event("c", 5.0, "CARD_REFUND")):
        row = mapping.row(item, withheld)
        assert row is not None and row.tax is None
    # a tax payment is the tax as a whole, whatever the details say
    lump = mapping.row(event("v", -0.19, "SSP_CORPORATE_ACTION_CASH", subtitle="Vorabpauschale"))
    back = mapping.row(event("k", 2.87, "SSP_TAX_CORRECTION", "Steuerkorrektur"), withheld)
    assert lump is not None and back is not None
    assert (lump.tax, back.tax) == (Decimal("0.19"), Decimal("-2.87"))


def test_sync_reads_stores_and_keeps_the_tax(committed_db: sessionmaker[Session]) -> None:
    fake = FakeSession()
    fake.details["d1"] = tax_details("-1,00 €", "Geschäft")
    fake.details["s1"] = tax_details("3,00 €")
    items = [dividend(), sale(), event("c", -5.0)]
    first = sync(committed_db, fake, items, None)
    assert [t.tax for t in stored(committed_db)] == [Decimal("1.00"), Decimal("3.00"), None]

    fake.details = {}  # failed requests: the known taxes stay
    result = sync(committed_db, fake, items, first.connection_id)
    assert "corrected" not in (result.message or "")
    assert [t.tax for t in stored(committed_db)] == [Decimal("1.00"), Decimal("3.00"), None]

    fake.details["d1"] = tax_details("-2,00 €", "Geschäft")  # only the tax changes
    result = sync(committed_db, fake, items, first.connection_id)
    assert "1 corrected transaction" in (result.message or "")
    assert [t.tax for t in stored(committed_db)] == [Decimal("2.00"), Decimal("3.00"), None]


def test_failed_details_store_the_row_without_tax(committed_db: sessionmaker[Session]) -> None:
    sync(committed_db, FakeSession(), [dividend()], None)
    [t] = stored(committed_db)
    assert (t.tax, t.purpose, t.amount) == (None, "Bardividende", Decimal("7.50"))


class Counting(FakeSession):
    def __init__(self, items: list[dict[str, Any]], failure: SyncError | None) -> None:
        super().__init__()
        self.pages = [(items, None)]
        self.failure = failure
        self.requested: list[str] = []
        self.rows: list[Any] = []

    def detail(self, event_id: str) -> Any:
        self.requested.append(event_id)
        if event_id.startswith("ok"):
            return tax_details("1,00 €")
        if event_id.startswith("t"):
            return details(OTHER)
        assert self.failure is not None
        raise self.failure

    def run(self) -> None:
        session = self

        class Sink:
            def transactions(self, ext: str, rows: list[Any], available: bool) -> None:
                session.rows = rows

            def __getattr__(self, name: str) -> Any:
                return lambda *args: None

        credentials = {"phone": "0170123456", "pin": "1234"}
        connector(self).sync(credentials, lambda _e: TODAY, Sink(), FakeChallenge())


@pytest.mark.parametrize("failure", [NoAnswer("no"), SyncError("Could not reach Trade Republic")])
def test_tax_requests_stop_after_repeated_failures(failure: SyncError) -> None:
    items = [sale(f"a{i}") for i in range(4)] + [sale("ok1")]
    items += [sale(f"b{i}") for i in range(8)]
    transfer = event("t", -1.0, "BANK_TRANSACTION_OUTGOING")
    fake = Counting([*items, transfer], failure)
    fake.run()
    # 4 failures, a success resets the count, 5 more; transfers are still asked
    assert fake.requested == [i["id"] for i in items[:10]] + ["t"]
    assert len(fake.rows) == len(items) + 1
    assert [r.tax for r in fake.rows if r.tax is not None] == [Decimal("1.00")]


def test_a_broken_connection_still_fails_a_transfer() -> None:
    transfer = event("x", -1.0, "BANK_TRANSACTION_OUTGOING")
    with pytest.raises(SyncError, match="reach"):
        Counting([transfer], SyncError("Could not reach Trade Republic")).run()
