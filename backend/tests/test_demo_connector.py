import json
import threading
import time
from collections.abc import Callable
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.config import Settings
from ebbflow.connectors import available_connectors
from ebbflow.connectors.base import SyncError
from ebbflow.connectors.demo import DemoConnector
from ebbflow.domain import AccountInfo, AccountKind, PositionRow, TransactionRow
from ebbflow.models.banking import Account, Connection, SyncRun
from ebbflow.sync.runtime import SyncRuntime

TODAY = date(2026, 12, 13)
SINCE = date(2026, 9, 1)


class Clock:
    """Advances 1 s per call, so the 3 s approval wait ends after a few polls."""

    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        self.t += 1.0
        return self.t


class Sink:
    def __init__(self) -> None:
        self.accounts: list[AccountInfo] = []
        self.balances: dict[str, Decimal] = {}
        self.rows: dict[str, list[TransactionRow]] = {}
        self.depots: dict[str, list[PositionRow]] = {}

    def account(self, info: AccountInfo) -> None:
        self.accounts.append(info)

    def balance(self, external_id: str, day: date, amount: Decimal) -> None:
        self.balances[external_id] = amount

    def transactions(self, external_id: str, rows: list[TransactionRow], available: bool) -> None:
        assert external_id not in self.rows
        self.rows[external_id] = rows

    def positions(self, external_id: str, rows: list[PositionRow]) -> None:
        self.depots[external_id] = rows

    def note(self, code: str, text: str, **params: str | int) -> None:
        pass


class Challenge:
    def __init__(self, tan: str = "123456") -> None:
        self.tan = tan
        self.approvals: list[str] = []
        self.questions: list[str] = []

    def await_approval(self, message: str, is_approved: Callable[[], bool]) -> None:
        self.approvals.append(message)
        for _ in range(10):
            if is_approved():
                return
        raise AssertionError("never approved")

    def ask(self, message: str) -> str:
        self.questions.append(message)
        return self.tan


def run(login: str = "alice", pin: str = "1234", tan: str = "123456") -> tuple[Sink, Challenge]:
    sink, challenge = Sink(), Challenge(tan)
    DemoConnector(now=Clock(), today=lambda: TODAY).sync(
        {"login": login, "pin": pin}, lambda _ext: SINCE, sink, challenge
    )
    return sink, challenge


def test_demo_emits_accounts_with_kinds() -> None:
    sink, challenge = run()
    assert [(a.external_id, a.bank_name, a.kind) for a in sink.accounts] == [
        ("demo-giro", "Girokonto", AccountKind.CURRENT),
        ("demo-visa", "Visa Kreditkarte", AccountKind.CREDIT_CARD),
        ("demo-tagesgeld", "Tagesgeld", AccountKind.INSTANT_SAVINGS),
        ("demo-festgeld", "Festgeld 12 Monate", AccountKind.FIXED_TERM),
        ("demo-depot", "Demo Depot", AccountKind.DEPOT),
    ]
    assert challenge.approvals == ["Please approve in the demo app"]
    assert challenge.questions == ["Enter the TAN shown in the demo app (any 6 digits)"]
    giro = sink.rows["demo-giro"]
    assert giro and all(SINCE <= r.booking_date <= TODAY for r in giro)
    assert any(r.amount > 0 and r.counterparty_name == "Demo Arbeitgeber GmbH" for r in giro)
    assert all(r.amount < 0 for r in sink.rows["demo-visa"])
    for rows in sink.rows.values():
        for r in rows:
            assert r.amount.as_tuple().exponent == -2
            assert r.counterparty_name and r.counterparty_name.startswith("Demo ")
            assert r.counterparty_iban and len(r.counterparty_iban) == 22
            assert r.counterparty_iban.startswith("DE000000")
            assert r.bank_id is None
            json.dumps(r.raw)


def test_demo_income_has_a_known_tax() -> None:
    sink, _ = run()
    income = sink.rows["demo-tagesgeld"]
    taxed = [r for r in income if r.tax is not None]
    assert {r.purpose for r in taxed} == {"Zinsgutschrift", "Dividende"}
    assert all(r.tax is not None and r.tax > 0 and r.amount > 0 for r in taxed)


def test_festgeld_is_balance_only() -> None:
    sink, _ = run()
    festgeld = next(a for a in sink.accounts if a.external_id == "demo-festgeld")
    assert festgeld.supports_balance and not festgeld.supports_transactions
    assert "demo-festgeld" in sink.balances
    assert "demo-festgeld" not in sink.rows


def test_depot_balance_is_the_sum_of_its_positions() -> None:
    sink, _ = run()
    positions = sink.depots["demo-depot"]
    assert 3 <= len(positions) <= 4 and all(p.isin.startswith("XF") for p in positions)
    assert sink.balances["demo-depot"] == sum(p.value or 0 for p in positions)
    assert any(p.price is not None and p.price < p.average_price for p in positions)
    assert "demo-depot" not in sink.rows


def test_same_window_same_rows() -> None:
    a, _ = run()
    b, _ = run()
    assert a.rows == b.rows
    assert a.balances == b.balances
    sink, challenge = Sink(), Challenge()
    DemoConnector(now=Clock(), today=lambda: TODAY).sync(
        {"login": "alice", "pin": "1234"}, lambda _e: date(2026, 11, 1), sink, challenge
    )
    for ext, rows in sink.rows.items():
        assert rows == [r for r in a.rows[ext] if r.booking_date >= date(2026, 11, 1)]
    other, _ = run(login="bob")
    assert other.balances != a.balances


def test_wrong_tan_fails() -> None:
    with pytest.raises(SyncError, match="Wrong TAN"):
        run(tan="12345")
    with pytest.raises(SyncError, match="Wrong TAN"):
        run(tan="12345a")


def test_wrong_pin_fails() -> None:
    sink, challenge = Sink(), Challenge()
    with pytest.raises(SyncError, match="Wrong PIN"):
        DemoConnector(now=Clock()).sync(
            {"login": "a", "pin": "0000"}, lambda _e: SINCE, sink, challenge
        )
    assert challenge.approvals == [] and challenge.questions == []


def test_approval_needs_three_seconds() -> None:
    t = [0.0]
    seen: list[bool] = []

    class Probe(Challenge):
        def await_approval(self, message: str, is_approved: Callable[[], bool]) -> None:
            for t[0] in (0.0, 2.9, 3.0):
                seen.append(is_approved())

    DemoConnector(now=lambda: t[0], today=lambda: TODAY).sync(
        {"login": "a", "pin": "1"}, lambda _e: SINCE, Sink(), Probe()
    )
    assert seen == [False, False, True]


def test_registered_only_when_enabled() -> None:
    assert list(available_connectors(Settings(enable_demo_connector=False))) == [
        "dkb",
        "trade_republic",
    ]
    on = available_connectors(Settings(enable_demo_connector=True))
    assert list(on) == ["dkb", "trade_republic", "demo"] and on["demo"].name == "Demo bank"


def test_demo_full_run_through_runtime(committed_db: sessionmaker[Session]) -> None:
    with committed_db() as s:
        c = Connection(connector_id="demo", label="d", fields={"login": "alice"})
        s.add(c)
        s.commit()
        conn_id = c.id
    rt = SyncRuntime(
        committed_db, {"demo": DemoConnector(now=Clock())}, approval_timeout=5, poll_interval=0.01
    )
    run_id = rt.start(conn_id, {"pin": "1234"})

    answered: list[bool] = []

    def answer_when_asked() -> None:
        for _ in range(500):
            with committed_db() as s:
                st = s.scalar(select(SyncRun.status).where(SyncRun.id == run_id))
            if st == "awaiting_input":
                rt.answer(run_id, "123456")
                answered.append(True)
                return
            time.sleep(0.01)

    helper = threading.Thread(target=answer_when_asked, daemon=True)
    helper.start()
    rt.join(run_id, 10)
    helper.join(5)
    with committed_db() as s:
        assert s.scalar(select(SyncRun.status).where(SyncRun.id == run_id)) == "done"
        count = select(func.count()).select_from(Account).where(Account.connection_id == conn_id)
        assert s.scalar(count) == 5
    assert answered == [True]
