from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.connectors.base import SyncError
from ebbflow.connectors.trade_republic.adapter import NoAnswer
from ebbflow.connectors.trade_republic.connector import TradeRepublicConnector, normalize_phone
from ebbflow.models.banking import (
    Account,
    BalanceSnapshot,
    Category,
    Connection,
    Position,
    SyncRun,
    Transaction,
)
from ebbflow.sync.runtime import SyncRuntime
from tests.trade_republic.events import details, event

TODAY = date(2026, 12, 22)
OWN = "DE00000000000000000011"  # DE00 test range
OTHER = "DE00000000000000000022"


class FakeSession:
    def __init__(self) -> None:
        self.settings: Any = {"cashAccount": {"iban": OWN}}
        self.pages: list[tuple[list[dict[str, Any]], str | None]] = [([event()], None)]
        self.details: dict[str, Any] = {}
        self.positions: Any = [
            {"isin": "XF0000000001", "netSize": "2", "averageBuyIn": "10"},
            {"isin": "XF0000000002", "netSize": "1", "averageBuyIn": "5"},
        ]
        self.prices: dict[str, str] = {"XF0000000001": "12.5", "XF0000000002": "4"}
        self.asked: list[str | None] = []

    def account_settings(self) -> Any:
        return self.settings

    def cash(self) -> Any:
        return [{"currencyId": "EUR", "amount": 100.5}]

    def timeline(self, after: str | None) -> Any:
        self.asked.append(after)
        items, cursor = self.pages[min(len(self.asked) - 1, len(self.pages) - 1)]
        return {"items": items, "cursors": {"after": cursor}}

    def detail(self, event_id: str) -> Any:
        if event_id not in self.details:
            raise NoAnswer("no")
        return self.details[event_id]

    def portfolio(self) -> Any:
        if isinstance(self.positions, Exception):
            raise self.positions
        return {"categories": [{"positions": self.positions}]}

    def instrument(self, isin: str) -> Any:
        return {"shortName": f"Name {isin[-1]}", "exchangeIds": ["LSX"]}

    def ticker(self, isin: str, exchange: str) -> Any:
        if isin not in self.prices:
            raise NoAnswer("no")
        return {"last": {"price": self.prices[isin]}}


def connector(session: FakeSession, seen: list[dict[str, Any]] | None = None) -> Any:
    @contextmanager
    def open_session(**kwargs: Any) -> Iterator[FakeSession]:
        if seen is not None:
            seen.append(kwargs)
        yield session

    return TradeRepublicConnector(open_session=open_session, today=lambda: TODAY)


def run(sf: sessionmaker[Session], session: FakeSession, conn_id: int | None = None) -> SyncRun:
    with sf() as s:
        if conn_id is None:
            c = Connection(
                connector_id="trade_republic", label="tr", fields={"phone": "0170123456"}
            )
            s.add(c)
            s.commit()
            conn_id = c.id
    rt = SyncRuntime(sf, {"trade_republic": connector(session)}, 5, 0.01)
    run_id = rt.start(conn_id, {"pin": "1234"})
    rt.join(run_id, 10)
    with sf() as s:
        return s.scalars(select(SyncRun).where(SyncRun.id == run_id)).one()


def account(s: Session, external_id: str) -> Account:
    return s.scalars(select(Account).where(Account.external_id == external_id)).one()


def balance(s: Session, external_id: str) -> Decimal | None:
    q = select(BalanceSnapshot.balance).where(
        BalanceSnapshot.account_id == account(s, external_id).id
    )
    return s.scalars(q).one_or_none()


def test_phone_and_pin_are_checked_before_any_request() -> None:
    assert normalize_phone("0170 123-4567") == "+491701234567"
    assert normalize_phone("0049 170 1234567") == "+491701234567"
    assert normalize_phone("+49 (0) 170/1234567") == "+491701234567"
    assert normalize_phone("491701234567") == "+491701234567"
    seen: list[dict[str, Any]] = []
    c = connector(FakeSession(), seen)
    bad = [("", "1234"), ("abc", "1234"), ("+49170", "1234"), ("+" + "1" * 16, "1234")]
    bad += [("0170123456", p) for p in ("", "123", "12345", "12a4")]
    for phone, pin in bad:
        with pytest.raises(SyncError):
            c.sync({"phone": phone, "pin": pin}, lambda _e: TODAY, None, None)
    assert seen == []


def test_full_sync(committed_db: sessionmaker[Session]) -> None:
    fake = FakeSession()
    fake.pages = [
        (
            [
                event("a", -4.5),
                event("t", -200.0, "BANK_TRANSACTION_OUTGOING", "Ich", "Gesendet"),
                event("b", -30.0, "trading_trade_executed", "Amazon", "Kauforder"),
                event("p", -9.0, status="PENDING"),
                event("c", -1.0, status="CANCELED"),
            ],
            None,
        )
    ]
    fake.details["t"] = details(OWN, "Eigenes Geld")
    result = run(committed_db, fake)
    assert (result.status, result.error) == ("done", None)
    assert result.message is not None and "Pending payments not included yet: 1." in result.message
    assert result.result is not None
    assert [(n["code"], n["params"]) for n in result.result["notes"]] == [
        ("pending_payments", {"n": 1})
    ]
    with committed_db() as s:
        assert account(s, "cash").iban == OWN and account(s, "cash").kind == "current"
        assert balance(s, "cash") == Decimal("100.50")
        rows = {
            t.raw["id"]: (s.get(Category, t.category_id) if t.category_id else None, t.purpose)
            for t in s.scalars(select(Transaction))
        }
        assert set(rows) == {"a", "t", "b"}
        keys = {k: c.key if c else None for k, (c, _) in rows.items()}
        assert keys == {"a": None, "t": "transfer", "b": "savings"}
        assert rows["t"][1] == "Eigenes Geld"
        assert account(s, "depot").kind == "depot"
        assert balance(s, "depot") == Decimal("29.00")
        positions = s.scalars(select(Position).order_by(Position.isin)).all()
        assert [(p.name, p.value) for p in positions] == [
            ("Name 1", Decimal("25.00")),
            ("Name 2", Decimal("4.00")),
        ]


def test_resync_keeps_the_iban_and_replaces_positions(
    committed_db: sessionmaker[Session],
) -> None:
    fake = FakeSession()
    first = run(committed_db, fake)
    fake.settings, fake.asked = {}, []
    fake.positions = []
    assert run(committed_db, fake, first.connection_id).status == "done"
    with committed_db() as s:
        assert account(s, "cash").iban == OWN
        assert s.scalars(select(Position)).all() == []
        assert balance(s, "depot") == Decimal("0.00")
        assert len(s.scalars(select(Transaction)).all()) == 1


def test_missing_price_keeps_the_old_balance(committed_db: sessionmaker[Session]) -> None:
    fake = FakeSession()
    first = run(committed_db, fake)
    fake.prices = {"XF0000000001": "99"}
    result = run(committed_db, fake, first.connection_id)
    assert result.message is not None and "prices missing: 1." in result.message
    assert result.result is not None
    assert result.result["notes"][0]["code"] == "depot_prices_missing"
    assert result.result["notes"][0]["params"] == {"n": 1}
    with committed_db() as s:
        assert balance(s, "depot") == Decimal("29.00")
        assert [p.value for p in s.scalars(select(Position).order_by(Position.isin))] == [
            Decimal("198.00"),
            None,
        ]


@pytest.mark.parametrize(
    "failure, note",
    [
        (SyncError("Could not reach Trade Republic"), "Could not reach Trade Republic"),
        (RuntimeError("secret marker"), "unexpected error"),
        ("garbage", "unexpected format"),
    ],
)
def test_a_failing_depot_keeps_the_cash_account_and_old_positions(
    committed_db: sessionmaker[Session],
    caplog: pytest.LogCaptureFixture,
    failure: Any,
    note: str,
) -> None:
    fake = FakeSession()
    first = run(committed_db, fake)
    fake.positions = failure
    fake.asked = []
    fake.pages = [([event("new", -2.0)], None)]
    result = run(committed_db, fake, first.connection_id)
    assert result.status == "done" and result.message is not None and note in result.message
    assert "secret marker" not in result.message + caplog.text
    assert result.result is not None
    (stored,) = result.result["notes"]
    expected = "depot_unexpected" if isinstance(failure, RuntimeError) else "depot_failed"
    assert stored["code"] == expected
    assert (note in stored["params"].get("detail", "")) == (expected == "depot_failed")
    with committed_db() as s:
        assert len(s.scalars(select(Position)).all()) == 2
        assert len(s.scalars(select(Transaction)).all()) == 2


def test_a_failing_cash_account_fails_the_sync(committed_db: sessionmaker[Session]) -> None:
    fake = FakeSession()
    fake.pages = [([event(currency="USD")], None)]
    result = run(committed_db, fake)
    assert result.status == "failed"
    assert result.error == "Trade Republic answered in an unexpected format"


def test_iban_learned_later_recategorizes(committed_db: sessionmaker[Session]) -> None:
    fake = FakeSession()
    fake.settings = {}
    fake.pages = [([event("t", -5.0, "BANK_TRANSACTION_OUTGOING", "Zed", "Gesendet")], None)]
    fake.details["t"] = details(OTHER)
    first = run(committed_db, fake)
    with committed_db() as s:
        assert s.scalars(select(Transaction.category_id)).one() is None
    fake.settings, fake.asked = {"cashAccount": {"iban": OTHER}}, []
    run(committed_db, fake, first.connection_id)
    with committed_db() as s:
        category = s.get(Category, s.scalars(select(Transaction.category_id)).one())
        assert category is not None and category.key == "transfer"


def sync_items(fake: FakeSession, since: Callable[[str], date]) -> list[str]:
    class Sink:
        def __init__(self) -> None:
            self.ids: list[str] = []

        def account(self, info: Any) -> None: ...

        def balance(self, *args: Any) -> None: ...

        def transactions(self, ext: str, rows: list[Any], available: bool) -> None:
            self.ids = [r.bank_id for r in rows]

        def positions(self, *args: Any) -> None: ...

        def note(self, code: str, text: str, **params: str | int) -> None: ...

    sink = Sink()
    connector(fake).sync({"phone": "0170123456", "pin": "1234"}, since, sink, FakeChallenge())
    return sink.ids


class FakeChallenge:
    def await_approval(self, message: str, is_approved: Callable[[], bool]) -> None: ...

    def ask(self, message: str) -> str:
        return ""


def at(event_id: str, day: str) -> dict[str, Any]:
    return event(event_id, timestamp=f"{day}T12:00:00.000+0000")


def test_paging_stops_at_a_page_older_than_the_window() -> None:
    fake = FakeSession()
    fake.pages = [
        ([at("a", "2026-12-01"), at("old", "2026-01-01")], "c1"),
        ([at("b", "2026-11-01"), at("a", "2026-12-01")], "c2"),
        ([at("x", "2026-01-01")], "c3"),
        ([at("never", "2026-12-01")], None),
    ]
    # a recent since_for still reads 60 days
    assert sync_items(fake, lambda _e: TODAY) == ["a", "b"]
    assert fake.asked == [None, "c1", "c2"]


def test_paging_stops_at_a_repeated_cursor() -> None:
    fake = FakeSession()
    fake.pages = [([at("a", "2026-12-01")], "c1")]
    assert sync_items(fake, lambda _e: date(2026, 1, 1)) == ["a"]
    assert fake.asked == [None, "c1"]


def test_endless_paging_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("ebbflow.connectors.trade_republic.connector._MAX_PAGES", 3)

    class Endless(FakeSession):
        def timeline(self, after: str | None) -> Any:
            self.asked.append(after)
            return {"items": [], "cursors": {"after": str(len(self.asked))}}

    with pytest.raises(SyncError, match="more pages"):
        sync_items(Endless(), lambda _e: TODAY)


def private(event_id: str, kind: str, day: str) -> dict[str, Any]:
    return event(
        event_id, -101.0, kind, "Private Equity", "Kauforder", timestamp=f"{day}T12:00:00.000+0000"
    )


def test_private_order_is_booked_once_across_syncs(committed_db: sessionmaker[Session]) -> None:
    order = private("o", "private_markets_order_created", "2026-12-20")
    fake = FakeSession()
    fake.pages = [([order], None)]
    first = run(committed_db, fake)
    with committed_db() as s:
        assert s.scalars(select(Transaction)).all() == []
    trade = private("t", "private_markets_trade_executed", "2026-12-21")
    fake.pages, fake.asked = [([trade, order], None)], []
    run(committed_db, fake, first.connection_id)
    with committed_db() as s:
        assert [t.raw["id"] for t in s.scalars(select(Transaction))] == ["t"]


def test_old_private_order_without_execution_is_booked() -> None:
    fake = FakeSession()
    fake.pages = [([private("o", "private_markets_order_created", "2026-12-07")], None)]
    assert sync_items(fake, lambda _e: TODAY) == ["o"]
