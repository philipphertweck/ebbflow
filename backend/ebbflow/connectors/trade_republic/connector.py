import logging
import re
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from ebbflow.connectors.base import ChallengeHandler, Field, SyncError, SyncSink
from ebbflow.connectors.trade_republic import adapter, mapping
from ebbflow.connectors.trade_republic.adapter import NoAnswer, TradeRepublicSession
from ebbflow.domain import AccountInfo, AccountKind, PositionRow

log = logging.getLogger(__name__)

CASH = "cash"  # constant ids: a missing field can never create a second account
DEPOT = "depot"
# Card payments can stay pending for weeks before they count; the ids are stable.
_MIN_WINDOW = timedelta(days=60)
_MAX_PAGES = 1000
# Each unanswered request costs the adapter's full timeout; a first sync has hundreds of them.
_MAX_TAX_FAILURES = 5


def normalize_phone(phone: str) -> str:
    """+<country><number>; a leading 0 means Germany, 00 means +."""
    text = re.sub(r"[\s\-./]", "", phone)
    if text.startswith("00"):
        text = "+" + text[2:]
    elif text.startswith("0"):
        text = "+49" + text[1:]
    elif not text.startswith("+"):
        text = "+" + text
    digits = text[1:].replace("(0)", "")
    if not re.fullmatch(r"[0-9]{8,15}", digits):
        raise SyncError("Enter the phone number like +49 170 1234567")
    return "+" + digits


def _timeline(session: TradeRepublicSession, start: date) -> list[dict[str, Any]]:
    """All events booked since `start`."""
    items: dict[str, dict[str, Any]] = {}
    seen: set[str] = set()
    after = None
    for _ in range(_MAX_PAGES):
        page, after = mapping.page(session.timeline(after))
        recent = [i for i in page if mapping.booking_date(i) >= start]
        items.update((i["id"], i) for i in recent)
        if (page and not recent) or after is None or after in seen:
            return list(items.values())
        seen.add(after)
    raise SyncError("Trade Republic sent more pages of transactions than Ebbflow reads")


class TradeRepublicConnector:
    id = "trade_republic"
    name = "Trade Republic"

    def __init__(
        self,
        open_session: Callable[
            ..., AbstractContextManager[TradeRepublicSession]
        ] = adapter.open_session,
        today: Callable[[], date] = date.today,
    ) -> None:
        self._open = open_session
        self._today = today
        self.credential_fields = [
            Field("phone", "Phone number", "text", False),
            Field("pin", "PIN", "password", True),
        ]

    def sync(
        self,
        credentials: dict[str, str],
        since_for: Callable[[str], date],
        sink: SyncSink,
        challenge: ChallengeHandler,
    ) -> None:
        phone = normalize_phone(credentials.get("phone", ""))
        pin = credentials.get("pin", "")
        if not re.fullmatch(r"[0-9]{4}", pin):
            raise SyncError("The Trade Republic PIN has 4 digits")
        with self._open(
            phone=phone, pin=pin, ask=challenge.ask, approve=challenge.await_approval
        ) as session:
            self._cash(session, since_for, sink)
            # The cash account is committed; the depot must not cost it.
            try:
                self._depot(session, sink)
            except SyncError as exc:
                sink.note("depot_failed", f"Depot not updated: {exc}.", detail=str(exc))
            except Exception as exc:  # noqa: BLE001 - type only, the text can carry data
                log.error("Trade Republic depot failed: %s", type(exc).__name__)
                sink.note("depot_unexpected", "Depot not updated: unexpected error.")

    def _cash(
        self,
        session: TradeRepublicSession,
        since_for: Callable[[str], date],
        sink: SyncSink,
    ) -> None:
        today = self._today()
        own_iban = mapping.cash_iban(session.account_settings())
        sink.account(
            AccountInfo(
                CASH,
                "Trade Republic Girokonto",
                AccountKind.CURRENT,
                "EUR",
                True,
                True,
                own_iban,
            )
        )
        sink.balance(CASH, today, mapping.cash_balance(session.cash()))
        start = min(since_for(CASH), today - _MIN_WINDOW)
        items = _timeline(session, start)
        withheld = mapping.withheld_orders(items, today)
        rows = []
        tax_failures = 0  # in a row
        for item in items:
            if item["id"] in withheld or (row := mapping.row(item)) is None:
                continue
            if mapping.is_transfer(item):
                try:
                    row = mapping.row(item, session.detail(item["id"])) or row
                except NoAnswer:
                    # stored without IBAN and reference
                    row = replace(row, details_missing=True)
            elif mapping.has_tax_details(row) and tax_failures < _MAX_TAX_FAILURES:
                # shortcut: after that many the older taxes stay unknown; retry them in a
                # later sync if that happens in practice.
                try:
                    row = mapping.row(item, session.detail(item["id"])) or row
                    tax_failures = 0
                except SyncError:  # the tax is never worth the transactions
                    tax_failures += 1
            rows.append(row)
        sink.transactions(CASH, rows, True)
        if pending := sum(mapping.is_pending(i) for i in items):
            sink.note(
                "pending_payments", f"Pending payments not included yet: {pending}.", n=pending
            )

    def _depot(self, session: TradeRepublicSession, sink: SyncSink) -> None:
        holdings = mapping.holdings(session.portfolio())
        sink.account(
            AccountInfo(DEPOT, "Trade Republic Depot", AccountKind.DEPOT, "EUR", True, False)
        )
        rows: list[PositionRow] = []
        for holding in holdings:
            name, exchange, bond = holding.isin, None, False
            price = None
            try:
                name, exchange, bond = mapping.instrument(
                    session.instrument(holding.isin), holding.isin
                )
                if exchange:
                    price = mapping.price(session.ticker(holding.isin, exchange), bond)
            except NoAnswer:
                pass  # no price; anything else ends the depot and keeps the old positions
            rows.append(mapping.position_row(holding, name, price))
        sink.positions(DEPOT, rows)
        values = [r.value for r in rows if r.value is not None]
        if len(values) < len(rows):
            missing = len(rows) - len(values)
            sink.note(
                "depot_prices_missing",
                f"Depot balance not updated, prices missing: {missing}.",
                n=missing,
            )
        else:
            sink.balance(DEPOT, self._today(), sum(values, Decimal("0.00")))
