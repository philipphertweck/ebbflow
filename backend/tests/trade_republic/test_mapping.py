from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from ebbflow.connectors.base import SyncError
from ebbflow.connectors.trade_republic import mapping
from tests.trade_republic.events import details, event

IBAN = "DE00000000000000000011"  # DE00 test range


def test_card_payment() -> None:
    row = mapping.row(event(amount=-4.28))
    assert row is not None
    assert (row.amount, row.currency, row.bank_id) == (Decimal("-4.28"), "EUR", "e1")
    assert (row.counterparty_name, row.purpose, row.category_hint) == ("Demo Markt", None, None)
    assert "icon" not in row.raw and "avatar" not in row.raw and row.raw["id"] == "e1"


def test_booking_date_is_in_berlin() -> None:
    row = mapping.row(event(timestamp="2026-06-30T22:30:00.000+0000"))
    assert row is not None and row.booking_date == date(2026, 7, 1)


@pytest.mark.parametrize("timestamp", [None, "yesterday", "2026-12-01T10:00:00"])
def test_unusable_timestamp(timestamp: Any) -> None:
    with pytest.raises(SyncError, match="unexpected format"):
        mapping.row(event(timestamp=timestamp))


@pytest.mark.parametrize(
    "item",
    [
        event(status="CANCELED"),
        event(status="PENDING"),
        event(status=None),
        event(amount=None),
        event(amount=0),
        event(event_type="TRADING_SAVINGSPLAN_EXECUTION_PENDING"),
        event(event_type="IPO_SUBSCRIPTION_CREATED"),
        event(event_type="card_failed_transaction"),
        event(event_type="benefits_saveback_execution"),
        event(event_type="SAVEBACK_AGGREGATE"),
        event(event_type="ACQUISITION_TRADE_PERK"),
        event(event_type=None, subtitle="Saveback"),
        event(event_type=None, title="Aktien-Bonus"),
        event(event_type="private_markets_trade_executed", subtitle="1 % Bonus"),
    ],
)
def test_not_stored(item: dict[str, Any]) -> None:
    assert mapping.row(item) is None


@pytest.mark.parametrize(
    "item",
    [
        event(event_type="card_successful_transaction"),
        event(event_type="SOMETHING_NEW"),
        event(event_type=None),
        event(event_type="card_refund", amount=24.99),
        event(amount=4.2, event_type="CARD_TR_REFUND"),
        event(amount=-3.0, event_type="card_refund"),
    ],
)
def test_stored(item: dict[str, Any]) -> None:
    row = mapping.row(item)
    assert row is not None and row.amount == Decimal(str(item["amount"]["value"]))


def test_non_eur_and_broken_amounts_are_errors() -> None:
    broken = [event(currency="USD"), event(), event()]
    broken[1]["amount"] = {"currency": "EUR"}
    broken[2]["amount"] = "4"
    for item in broken:
        with pytest.raises(SyncError, match="unexpected format"):
            mapping.row(item)


def test_transfer_takes_iban_and_reference() -> None:
    item = event(event_type="BANK_TRANSACTION_OUTGOING", title="Ada", subtitle="Gesendet")
    row = mapping.row(item, details("de00 0000 0000 0000 0000 11", "Miete"))
    assert row is not None
    assert (row.counterparty_iban, row.purpose) == (IBAN, "Miete")
    bare = mapping.row(item)
    assert bare is not None and bare.counterparty_iban is None and bare.purpose is None


def test_transfer_without_event_type() -> None:
    assert mapping.is_transfer(event(event_type=None, subtitle="Fertig"))
    assert not mapping.is_transfer(event(event_type=None, subtitle="Kauforder"))
    assert not mapping.is_transfer(event(subtitle="Fertig"))


@pytest.mark.parametrize(
    "value", ["", "12345", "DEXX XXXX", "DE** **** 1234", "DE12XXXXXXXXXXXX1234", "DE" + "1" * 40]
)
def test_masked_or_malformed_ibans_are_dropped(value: str) -> None:
    assert mapping.iban(value) is None


def test_long_names_fit_the_column() -> None:
    row = mapping.row(event(title="x" * 400))
    assert row is not None and len(row.counterparty_name or "") == 255


@pytest.mark.parametrize(
    "hint, kwargs",
    [
        ("savings", {"event_type": "trading_trade_executed", "title": "Amazon"}),
        ("savings", {"event_type": "SAVINGS_PLAN_INVOICE_CREATED"}),
        ("savings", {"event_type": "SPARE_CHANGE_AGGREGATE"}),
        ("savings", {"event_type": "private_markets_trade_executed"}),
        ("savings", {"event_type": None, "subtitle": "Sparplan ausgeführt"}),
        ("savings", {"event_type": "timeline_legacy_migrated_events", "subtitle": "Kauforder"}),
        ("capital_income", {"event_type": "INTEREST_PAYOUT", "amount": 1.5}),
        ("capital_income", {"event_type": "ssp_corporate_action_invoice_cash", "amount": 2.0}),
        ("capital_income", {"event_type": None, "title": "Zinsen", "amount": 2.0}),
        ("capital_income", {"event_type": None, "subtitle": "Bardividende", "amount": 2.0}),
        ("taxes", {"event_type": "SSP_CORPORATE_ACTION_CASH", "amount": -2.0}),
        ("taxes", {"event_type": "ssp_tax_correction_invoice", "amount": 2.0}),
        ("taxes", {"event_type": None, "title": "Steuerkorrektur", "amount": 2.0}),
        ("taxes", {"event_type": "private_markets_order_created", "subtitle": "Vorabpauschale"}),
        ("cash", {"event_type": "CARD_SUCCESSFUL_ATM_WITHDRAWAL"}),
        ("transfer", {"event_type": "PAYMENT_INBOUND_APPLE_PAY", "amount": 50.0}),
        (None, {"event_type": "CARD_TRANSACTION", "title": "Zinsen"}),
        (None, {"event_type": "INCOMING_TRANSFER", "amount": 5.0}),
        (None, {"event_type": None}),
    ],
)
def test_category_hints(hint: str | None, kwargs: dict[str, Any]) -> None:
    row = mapping.row(event(**kwargs))
    assert row is not None and row.category_hint == hint


def test_private_order_is_left_out_with_its_execution_or_while_young() -> None:
    order = event("o", -101, "private_markets_order_created", "Private Equity", "Kauforder")
    trade = event("t", -101, "private_markets_trade_executed", "Private Equity", "Kauforder")
    other = event("u", -50, "private_markets_trade_executed", "Private Equity", "Kauforder")
    later = date(2027, 1, 1)  # the order of 2026-12-10 is older than 14 days
    assert mapping.withheld_orders([order, trade], later) == {"o"}
    assert mapping.withheld_orders([order, other], later) == set()
    assert mapping.withheld_orders([order, order | {"id": "o2"}, trade], later) == {"o"}
    assert mapping.withheld_orders([order, other], date(2026, 12, 24)) == {"o"}
    assert mapping.withheld_orders([order], date(2026, 12, 25)) == set()


def test_cash_settings_and_balance() -> None:
    assert mapping.cash_iban({"cashAccount": {"iban": IBAN}}) == IBAN
    assert mapping.cash_iban({}) is None
    answer = [{"currencyId": "USD", "amount": 1}, {"currencyId": "EUR", "amount": 1234.1}]
    assert mapping.cash_balance(answer) == Decimal("1234.10")
    no_amount: list[Any] = [{}, [], [{"currencyId": "EUR"}]]
    for broken in no_amount:
        with pytest.raises(SyncError):
            mapping.cash_balance(broken)


def position(isin: str, size: str, average: str) -> dict[str, str]:
    return {"isin": isin, "netSize": size, "averageBuyIn": average}


def test_holdings_merge_the_same_isin() -> None:
    answer = {
        "categories": [
            {"positions": [position("XF0000000001", "1", "10")]},
            {
                "positions": [
                    position("XF0000000001", "3", "20"),
                    position("XF0000000002", "0", "1"),
                ]
            },
        ]
    }
    assert mapping.holdings(answer) == [
        mapping.Holding("XF0000000001", Decimal(4), Decimal("17.5"))
    ]
    assert mapping.holdings({"categories": []}) == []


@pytest.mark.parametrize(
    "answer",
    [
        {},
        [],
        {"categories": [{}]},
        {"categories": [{"positions": [{"isin": "XF0000000001"}]}]},
        {"categories": [{"positions": [position("short", "1", "1")]}]},
    ],
)
def test_incomplete_portfolio_is_an_error(answer: Any) -> None:
    with pytest.raises(SyncError, match="unexpected format"):
        mapping.holdings(answer)


def test_prices_values_and_bonds() -> None:
    assert mapping.instrument({"shortName": "A", "exchangeIds": ["LSX", "X"]}, "i") == (
        "A",
        "LSX",
        False,
    )
    assert mapping.instrument({}, "XF0000000001") == ("XF0000000001", None, False)
    assert mapping.instrument({"shortName": "Bund Feb. 2031"}, "i")[2]
    assert not mapping.instrument({"shortName": "iBonds Dec 2028", "typeId": "fund"}, "i")[2]
    assert mapping.instrument({"typeId": "bond"}, "i")[2]
    assert mapping.price({"last": {"price": "98.5"}}, bond=True) == Decimal("0.985")
    unpriced: list[Any] = [{}, {"last": {}}, {"last": {"price": "NaN"}}, {"last": {"price": "0"}}]
    for broken in unpriced:
        assert mapping.price(broken, bond=False) is None
    holding = mapping.Holding("XF0000000001", Decimal("1.5"), Decimal(2))
    assert mapping.position_row(holding, "A", Decimal("3.333333")).value == Decimal("5.00")
    assert mapping.position_row(holding, "A", None).value is None


def test_page_shape() -> None:
    assert mapping.page({"items": [], "cursors": {}}) == ([], None)
    shapes: list[Any] = [{}, {"items": [{}], "cursors": {}}, {"items": []}, []]
    for broken in shapes:
        with pytest.raises(SyncError, match="unexpected format"):
            mapping.page(broken)
