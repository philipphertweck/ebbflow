"""Pure mapping of Trade Republic's answers; see docs/specs/2026-12-22-m3-trade-republic.md."""

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

from pytr.tickers import bond_pattern

from ebbflow.connectors.base import SyncError
from ebbflow.domain import PositionRow, TransactionRow

UNEXPECTED = "Trade Republic answered in an unexpected format"
_BERLIN = ZoneInfo("Europe/Berlin")
_CENT = Decimal("0.01")
_PRICE = Decimal("0.000001")
_IBAN = re.compile(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}")
_ISIN = re.compile(r"[A-Z0-9]{12}")
_EURO = re.compile(r"([+\-−–]?)([0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+)(,[0-9]{1,2})?€")
_TAX_TITLES = {"Steuer", "Steuern"}
_LOGO_FIELDS = {"icon", "avatar"}
_STATUS_WORDS = {"Fertig", "Gesendet", "Abgeschlossen", "Ausgeführt"}
_NAME_LENGTH = 255

_SAVEBACK = {"ACQUISITION_TRADE_PERK", "BENEFITS_SAVEBACK_EXECUTION", "SAVEBACK_AGGREGATE"}
_PRIVATE_ORDER = "PRIVATE_MARKETS_ORDER_CREATED"
_PRIVATE_EXECUTED = {"PRIVATE_MARKETS_TRADE_EXECUTED", "PRIVATE_MARKET_FUND_TRADE_EXECUTED"}
_ORDER_MATCH = timedelta(days=14)
# These can carry an amount although no money moves (yet).
_NO_CASH = {
    "CARD_FAILED_TRANSACTION",
    "CARD_FAILED_VERIFICATION",
    "CARD_SUCCESSFUL_VERIFICATION",
    "CARD_VERIFICATION",
    "IPO_SUBSCRIPTION_CANCELLED",
    "IPO_SUBSCRIPTION_CREATED",
    "ORDER_CANCELED",
    "ORDER_CREATED",
    "ORDER_EXPIRED",
    "ORDER_REJECTED",
    "PRIVATE_MARKET_FUND_ORDER_RECEIVED",
    "TRADING_ORDER_CANCELLED",
    "TRADING_ORDER_CREATED",
    "TRADING_ORDER_EXPIRED",
    "TRADING_ORDER_REJECTED",
    "TRADING_SAVINGSPLAN_EXECUTION_FAILED",
    "TRADING_SAVINGSPLAN_EXECUTION_PENDING",
}
_TRANSFERS = {
    "ACCOUNT_TRANSFER_INCOMING",
    "BANK_TRANSACTION_INCOMING",
    "BANK_TRANSACTION_OUTGOING",
    "INCOMING_TRANSFER",
    "INCOMING_TRANSFER_DELEGATION",
    "JUNIOR_P2P_TRANSFER",
    "OUTGOING_TRANSFER",
    "OUTGOING_TRANSFER_DELEGATION",
    "PAYMENT_INBOUND",
    "PAYMENT_OUTBOUND",
}
_CASH_CORPORATE = "SSP_CORPORATE_ACTION_"  # ..._CASH, ..._INVOICE_CASH, ...

_HINT_TYPES = {
    "savings": {
        "BENEFITS_SPARE_CHANGE_EXECUTION",
        "IPO_SUBSCRIPTION_ALLOCATION",
        "IPO_TRADE_EXECUTED",
        "ORDER_EXECUTED",
        "SAVINGS_PLAN_EXECUTED",
        "SAVINGS_PLAN_INVOICE_CREATED",
        "SPARE_CHANGE_AGGREGATE",
        "TRADE_CORRECTED",
        "TRADE_INVOICE",
        "TRADING_SAVINGSPLAN_EXECUTED",
        "TRADING_TRADE_EXECUTED",
        _PRIVATE_ORDER,
        *_PRIVATE_EXECUTED,
    },
    "capital_income": {"CREDIT", "INTEREST_PAYOUT", "INTEREST_PAYOUT_CREATED"},
    "taxes": {"SSP_TAX_CORRECTION", "SSP_TAX_CORRECTION_INVOICE", "TAX_CORRECTION", "TAX_REFUND"},
    "cash": {"CARD_SUCCESSFUL_ATM_WITHDRAWAL"},
    "transfer": {
        "PAYMENT_INBOUND_APPLE_PAY",
        "PAYMENT_INBOUND_CREDIT_CARD",
        "PAYMENT_INBOUND_GOOGLE_PAY",
        "PAYMENT_INBOUND_SEPA_DIRECT_DEBIT",
        "PAYMENT-SERVICE-IN-PAYMENT-DIRECT-DEBIT",
    },
}
# Only where the event type is missing, as pytr's event.py decides.
_HINT_SUBTITLES = {
    "savings": {
        "Kauforder",
        "Limit Verkauf-Order neu abgerechnet",
        "Limit-Buy-Order",
        "Limit-Sell-Order",
        "Round up",
        "Sparplan ausgeführt",
        "Stop-Sell-Order",
        "Tilgung",
        "Verkaufsorder",
        "Wertlos",
    },
    "capital_income": {
        "Aktienprämiendividende",
        "Bardividende",
        "Bardividende korrigiert",
        "Dividende",
        "Dividende Wahlweise",
    },
    "taxes": {"Vorabpauschale"},
}
_HINT_TITLES = {"Private Equity": "savings", "Steuerkorrektur": "taxes", "Zinsen": "capital_income"}


@dataclass(frozen=True)
class Holding:
    isin: str
    quantity: Decimal
    average_price: Decimal


def _bad() -> SyncError:
    return SyncError(UNEXPECTED)


def _dict(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise _bad()
    return value


def _list(value: Any) -> list[Any]:
    if not isinstance(value, list):
        raise _bad()
    return value


def _decimal(value: Any) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        raise _bad()
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise _bad() from None
    if not number.is_finite():
        raise _bad()
    return number


def _text(value: Any) -> str:
    return value.replace("\x00", "").strip() if isinstance(value, str) else ""


def iban(value: Any) -> str | None:
    """None for anything that is not a complete IBAN, masked ones included."""
    text = "".join(_text(value).split()).upper()
    if len(text) > 34 or "XXXX" in text or not _IBAN.fullmatch(text):
        return None
    return text


def cash_iban(settings: Any) -> str | None:
    account = _dict(settings).get("cashAccount")
    return iban(account.get("iban")) if isinstance(account, dict) else None


def cash_balance(answer: Any) -> Decimal:
    for entry in _list(answer):
        if _dict(entry).get("currencyId") == "EUR":
            return _decimal(entry.get("amount")).quantize(_CENT, ROUND_HALF_UP)
    raise _bad()


def booking_date(item: dict[str, Any]) -> date:
    try:
        moment = datetime.fromisoformat(item["timestamp"])
    except (KeyError, TypeError, ValueError):
        raise _bad() from None
    if moment.tzinfo is None:
        raise _bad()
    return moment.astimezone(_BERLIN).date()


def page(answer: Any) -> tuple[list[dict[str, Any]], str | None]:
    """The items of one timeline page and the cursor of the next one."""
    body = _dict(answer)
    items = [_dict(item) for item in _list(body.get("items"))]
    if not all(isinstance(i.get("id"), str) and i["id"] for i in items):
        raise _bad()
    after = _dict(body.get("cursors")).get("after")
    if after is not None and not isinstance(after, str):
        raise _bad()
    return items, after or None


def _type(item: dict[str, Any]) -> str:
    """Upper-cased event type; "" where it is missing or says nothing."""
    kind = _text(item.get("eventType")).upper()
    return "" if kind == "TIMELINE_LEGACY_MIGRATED_EVENTS" else kind


def _status(item: dict[str, Any]) -> str:
    return _text(item.get("status")).upper()


def is_pending(item: dict[str, Any]) -> bool:
    return _status(item) == "PENDING" and item.get("amount") is not None


def is_transfer(item: dict[str, Any]) -> bool:
    kind = _type(item)
    return kind in _TRANSFERS or (not kind and item.get("subtitle") in ("Fertig", "Gesendet"))


def _is_bonus(item: dict[str, Any]) -> bool:
    """Listed as a negative amount, but Trade Republic pays for it."""
    kind, subtitle = _type(item), item.get("subtitle")
    if kind in _SAVEBACK:
        return True
    if subtitle == "1 % Bonus":  # private markets
        return True
    return not kind and (subtitle == "Saveback" or item.get("title") == "Aktien-Bonus")


def _is_private_order(item: dict[str, Any]) -> bool:
    kind = _type(item)
    if kind:
        return kind == _PRIVATE_ORDER
    action = item.get("action")
    payload = action.get("payload") if isinstance(action, dict) else None
    return item.get("title") == "Private Equity" and payload != item.get("id")


def withheld_orders(items: Iterable[dict[str, Any]], today: date) -> set[str]:
    """Ids of private market orders not to book: executed by another event in the list, or so
    young that the execution may still appear (stored rows are never removed)."""
    items = [i for i in items if _status(i) == "EXECUTED" and isinstance(i.get("amount"), dict)]
    executions = [
        i
        for i in items
        if _type(i) in _PRIVATE_EXECUTED
        or (not _type(i) and i.get("title") == "Private Equity" and not _is_private_order(i))
    ]
    result = set()
    for order in filter(_is_private_order, items):
        for execution in executions:
            if (
                execution["amount"].get("value") == order["amount"].get("value")
                and execution.get("subtitle") == order.get("subtitle")
                and abs(booking_date(execution) - booking_date(order)) <= _ORDER_MATCH
            ):
                executions.remove(execution)
                result.add(order["id"])
                break
        else:
            if today - booking_date(order) <= _ORDER_MATCH:
                result.add(order["id"])
    return result


def category_hint(item: dict[str, Any], amount: Decimal) -> str | None:
    kind, subtitle = _type(item), item.get("subtitle")
    if kind.startswith(_CASH_CORPORATE) and "CASH" in kind:
        if subtitle == "Aufruf von Zwischenpapieren":
            return "savings"
        if amount < 0 or subtitle == "Vorabpauschale":
            return "taxes"
        return "savings" if subtitle == "Tilgung" else "capital_income"
    if kind:
        if subtitle == "Vorabpauschale":  # also on private markets events
            return "taxes"
        return next((key for key, kinds in _HINT_TYPES.items() if kind in kinds), None)
    by_subtitle = next((key for key, words in _HINT_SUBTITLES.items() if subtitle in words), None)
    return by_subtitle or _HINT_TITLES.get(_text(item.get("title")))


def _detail_rows(details: Any) -> Iterator[tuple[str, str, str]]:
    """(section, title, text) of the table rows; details are optional, so odd shapes are
    skipped."""
    sections = details.get("sections") if isinstance(details, dict) else None
    for section in sections if isinstance(sections, list) else []:
        data = section.get("data") if isinstance(section, dict) else None
        for entry in data if isinstance(data, list) else []:
            detail = entry.get("detail") if isinstance(entry, dict) else None
            if isinstance(detail, dict):
                title = _text(entry.get("title"))
                yield _text(section.get("title")), title, _text(detail.get("text"))


def _euros(text: str) -> Decimal | None:
    """A German amount like "-1.234,56 €"; None for anything else."""
    match = _EURO.fullmatch("".join(text.split()))  # also drops non-breaking spaces
    if match is None:
        return None
    sign, whole, fraction = match.groups()
    whole = whole.replace(".", "")
    if len(whole) > 12:  # would not fit NUMERIC(14,2)
        return None
    number = Decimal(whole + (fraction or "").replace(",", ".")).quantize(_CENT)
    return -number if sign not in ("", "+") else number


def _withheld_tax(details: Any) -> Decimal | None:
    """Positive = withheld; 0 if details with euro amounts have no tax row, None if unknown."""
    rows = list(_detail_rows(details))
    found: set[Decimal | None] = set()
    for section, title, text in rows:
        if title in _TAX_TITLES:
            number = _euros(text)
            # Corporate actions ("Geschäft") show a withheld tax as negative, trades and
            # interest as positive.
            found.add(-number if number is not None and section == "Geschäft" else number)
    if not found:
        # Without any euro amount the details say nothing about money, as on some corrections.
        return Decimal("0.00") if any("€" in text for _, _, text in rows) else None
    return found.pop() if len(found) == 1 else None


def has_tax_details(row: TransactionRow) -> bool:
    """Whether the event's details say what tax was withheld."""
    return row.category_hint == "capital_income" or (
        row.category_hint == "savings" and row.amount > 0
    )


def row(item: dict[str, Any], details: Any = None) -> TransactionRow | None:
    """None if the event is not executed or moves no cash."""
    money = item.get("amount")
    if _status(item) != "EXECUTED" or money is None:
        return None
    if _type(item) in _NO_CASH or _is_bonus(item):
        return None
    amount = _decimal(_dict(money).get("value")).quantize(_CENT, ROUND_HALF_UP)
    if not amount:
        return None
    if money.get("currency") != "EUR":  # the account is EUR; never mix
        raise _bad()
    subtitle = _text(item.get("subtitle"))
    purpose = None if subtitle in _STATUS_WORDS else subtitle
    other_iban = None
    if is_transfer(item):
        rows = [(title, text) for _, title, text in _detail_rows(details) if text]
        other_iban = next((v for t, text in rows if t == "IBAN" and (v := iban(text))), None)
        purpose = next((text for t, text in rows if t == "Referenz"), purpose)
    hint = category_hint(item, amount)
    result = TransactionRow(
        booking_date=booking_date(item),
        value_date=None,
        amount=amount,
        currency="EUR",
        counterparty_name=_text(item.get("title"))[:_NAME_LENGTH] or None,
        counterparty_iban=other_iban,
        purpose=purpose or None,
        raw={k: v for k, v in item.items() if k not in _LOGO_FIELDS},
        bank_id=item["id"],
        category_hint=hint,
    )
    if hint == "taxes":  # the whole transaction is the tax
        return replace(result, tax=-amount)
    if details is not None and has_tax_details(result):
        return replace(result, tax=_withheld_tax(details))
    return result


def holdings(answer: Any) -> list[Holding]:
    """All positions of a portfolio answer, one per ISIN; raises unless it is complete."""
    merged: dict[str, Holding] = {}
    for category in _list(_dict(answer).get("categories")):
        for position in _list(_dict(category).get("positions")):
            entry = _dict(position)
            isin = _text(entry.get("isin") or entry.get("instrumentId"))
            if not _ISIN.fullmatch(isin):
                raise _bad()
            quantity = _decimal(entry.get("netSize"))
            average = _decimal(entry.get("averageBuyIn"))
            if not quantity:
                continue
            if (old := merged.get(isin)) is not None:
                total = old.quantity + quantity
                if total:
                    average = (old.quantity * old.average_price + quantity * average) / total
                quantity = total
            merged[isin] = Holding(isin, quantity, average.quantize(_PRICE, ROUND_HALF_UP))
    return list(merged.values())


def instrument(answer: Any, isin: str) -> tuple[str, str | None, bool]:
    """(name, first exchange, is a bond)."""
    body = answer if isinstance(answer, dict) else {}
    name = _text(body.get("shortName")) or _text(body.get("name")) or isin
    exchanges = body.get("exchangeIds")
    first = _text(exchanges[0]) if isinstance(exchanges, list) and exchanges else ""
    type_id = _text(body.get("typeId")).lower()
    # Without a type, pytr's rule: bond names carry their maturity month and year.
    bond = type_id == "bond" if type_id else bool(bond_pattern.search(name))
    return name[:_NAME_LENGTH], first or None, bond


def price(answer: Any, bond: bool) -> Decimal | None:
    try:
        number = _decimal(_dict(_dict(answer).get("last")).get("price"))
    except SyncError:
        return None
    if number <= 0:
        return None
    return number / 100 if bond else number  # bonds are quoted in percent


def position_row(holding: Holding, name: str, price: Decimal | None) -> PositionRow:
    return PositionRow(
        isin=holding.isin,
        name=name,
        quantity=holding.quantity,
        average_price=holding.average_price,
        price=None if price is None else price.quantize(_PRICE, ROUND_HALF_UP),
        value=None if price is None else (holding.quantity * price).quantize(_CENT, ROUND_HALF_UP),
    )
