from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fints.exceptions import (
    FinTSClientPINError,
    FinTSClientTemporaryAuthError,
    FinTSSCARequiredError,
)
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.config import Settings
from ebbflow.connectors import available_connectors
from ebbflow.connectors.base import SyncError
from ebbflow.connectors.dkb.adapter import FintsAccount
from ebbflow.connectors.dkb.connector import BLZ, URL, DkbConnector
from ebbflow.domain import AccountInfo, AccountKind, PositionRow, TransactionRow
from ebbflow.models.banking import Connection, SyncRun
from ebbflow.secrets import install_log_scrubbing
from ebbflow.sync.runtime import SyncRuntime

install_log_scrubbing()
TODAY = date(2026, 12, 13)


def acc(ext: str, t: int | None = 1, *, bal: bool = True, mt940: bool = True) -> FintsAccount:
    return FintsAccount(ext, f"Name {ext}", t, "EUR", bal, mt940, False, object())


class FakeSession:
    def __init__(self, accounts: list[FintsAccount], history: int | None = None) -> None:
        self._accounts = accounts
        self.history = history
        self.tx_calls: list[tuple[str, date, date]] = []

    def accounts(self) -> list[FintsAccount]:
        return self._accounts

    def max_history_days(self) -> int | None:
        return self.history

    def balance(self, a: FintsAccount) -> Decimal | None:
        return Decimal("12.50")

    def transactions(self, a: FintsAccount, start: date, end: date) -> list[TransactionRow]:
        self.tx_calls.append((a.external_id, start, end))
        return [TransactionRow(start, None, Decimal("-1.00"), "EUR", None, None, "x", {})]


class Sink:
    def __init__(self) -> None:
        self.accounts: list[AccountInfo] = []
        self.balances: dict[str, Decimal] = {}
        self.tx: dict[str, tuple[list[TransactionRow], bool]] = {}
        self.notes: list[str] = []

    def account(self, info: AccountInfo) -> None:
        self.accounts.append(info)

    def balance(self, external_id: str, day: date, amount: Decimal) -> None:
        self.balances[external_id] = amount

    def transactions(self, external_id: str, rows: list[TransactionRow], available: bool) -> None:
        self.tx[external_id] = (rows, available)

    def positions(self, external_id: str, rows: list[PositionRow]) -> None: ...

    def note(self, code: str, text: str, **params: str | int) -> None:
        assert code
        self.notes.append(text)


class Challenge:
    def __init__(self) -> None:
        self.approvals: list[str] = []

    def await_approval(self, message: str, is_approved: Callable[[], bool]) -> None:
        self.approvals.append(message)

    def ask(self, message: str) -> str:
        raise AssertionError


def opener(fake: FakeSession, seen: dict[str, Any] | None = None) -> Any:
    @contextmanager
    def open_session(**kw: Any) -> Iterator[FakeSession]:
        if seen is not None:
            seen.update(kw)
        yield fake

    return open_session


def connector(open_session: Any, product: str | None = "PROD") -> DkbConnector:
    return DkbConnector(
        Settings(fints_product_id=product, enable_demo_connector=False),
        open_session,
        today=lambda: TODAY,
    )


CREDS = {"login": "demo", "pin": "12345"}


def run(c: DkbConnector, sink: Sink, creds: dict[str, str] = CREDS) -> Challenge:
    ch = Challenge()
    c.sync(creds, lambda ext: TODAY - timedelta(days=30), sink, ch)
    return ch


def test_metadata_and_registration() -> None:
    c = connector(opener(FakeSession([])))
    assert (c.id, c.name) == ("dkb", "DKB")
    assert [(f.name, f.secret) for f in c.credential_fields] == [("login", False), ("pin", True)]
    assert set(available_connectors(Settings(enable_demo_connector=False))) == {
        "dkb",
        "trade_republic",
    }


def test_missing_product_number_before_session() -> None:
    def boom(**_: Any) -> Any:
        raise AssertionError("session opened")

    with pytest.raises(SyncError) as e:
        run(connector(boom, None), Sink())
    assert str(e.value) == "FinTS product number not configured"


def test_short_pin_rejected_before_session() -> None:
    def boom(**_: Any) -> Any:
        raise AssertionError("session opened")

    with pytest.raises(SyncError) as e:
        run(connector(boom), Sink(), {"login": "demo", "pin": "123"})
    assert str(e.value) == "PIN is too short"


def test_open_session_args_and_account_flow() -> None:
    fake = FakeSession([acc("A", 1), acc("B", 1, bal=False)])
    seen: dict[str, Any] = {}
    sink = Sink()
    ch = run(connector(opener(fake, seen)), sink)
    assert (seen["blz"], seen["url"], seen["login"], seen["pin"], seen["product_id"]) == (
        BLZ,
        URL,
        "demo",
        "12345",
        "PROD",
    )
    seen["approve"]("m", lambda: True)
    assert ch.approvals == ["m"]
    assert [a.kind for a in sink.accounts] == [AccountKind.CURRENT] * 2
    assert sink.balances == {"A": Decimal("12.50")}  # B has no balance support
    assert sink.tx["A"][1] is True and sink.tx["B"][1] is True


def test_balance_only_account_is_unavailable() -> None:
    fake = FakeSession([acc("F", 21, mt940=False)])
    sink = Sink()
    run(connector(opener(fake)), sink)
    assert sink.tx["F"] == ([], False)
    assert sink.accounts[0].supports_transactions is False
    assert fake.tx_calls == []


def test_window_from_since_for_and_clamped_by_history() -> None:
    fake = FakeSession([acc("A")])
    run(connector(opener(fake)), Sink())
    assert fake.tx_calls == [("A", TODAY - timedelta(days=30), TODAY)]
    fake = FakeSession([acc("A")], history=90)
    c = connector(opener(fake))
    c.sync(CREDS, lambda _e: TODAY - timedelta(days=365), Sink(), Challenge())
    assert fake.tx_calls == [("A", TODAY - timedelta(days=90), TODAY)]


def test_login_failure_pin_not_in_stored_error(committed_db: sessionmaker[Session]) -> None:
    @contextmanager
    def failing(**kw: Any) -> Iterator[FakeSession]:
        raise FinTSClientPINError(f"bad login pin={kw['pin']} user={kw['login']}")
        yield FakeSession([])  # pragma: no cover

    with committed_db() as s:
        conn = Connection(connector_id="dkb", label="t", fields={"login": "demo"})
        s.add(conn)
        s.commit()
        conn_id = conn.id
    rt = SyncRuntime(
        committed_db, {"dkb": connector(failing)}, approval_timeout=1, poll_interval=0.01
    )
    run_id = rt.start(conn_id, {"pin": "98765"})
    rt.join(run_id, 5)
    with committed_db() as s:
        run_row = s.scalar(select(SyncRun).where(SyncRun.id == run_id))
        assert run_row is not None
        assert run_row.status == "failed"
        assert run_row.error is not None and "98765" not in run_row.error
        assert "check login name and PIN" in run_row.error


def test_missing_login() -> None:
    with pytest.raises(SyncError, match="Login name is missing"):
        run(connector(opener(FakeSession([]))), Sink(), {"login": "", "pin": "12345"})


def test_no_operations_reported_raises() -> None:
    fake = FakeSession([acc("A", bal=False, mt940=False)])
    with pytest.raises(SyncError, match="did not report which operations are supported"):
        run(connector(opener(fake)), Sink())


def test_account_without_handle_noted_without_iban() -> None:
    nohandle = FintsAccount(
        "DE00000000000000000099", "Demo Karte", 51, "EUR", False, False, False, None
    )
    sink = Sink()
    run(connector(opener(FakeSession([acc("A"), nohandle]))), sink)
    assert sink.notes == [
        "Demo Karte: no SEPA account data from DKB, skipped balance and transactions"
    ]
    assert sink.tx["DE00000000000000000099"] == ([], False)


SENTINEL = "DE00000000000000000099"


@pytest.mark.parametrize(
    ("exc", "message"),
    [
        (Exception(f"Error response: <{SENTINEL}>"), "DKB returned an error during approval"),
        (
            ValueError(f"Could not find system_id {SENTINEL}"),
            "DKB login could not be completed (is the FinTS product number registered?)",
        ),
    ],
)
def test_raw_fints_errors_mapped_and_not_leaked(
    exc: Exception,
    message: str,
    committed_db: sessionmaker[Session],
    caplog: pytest.LogCaptureFixture,
) -> None:
    @contextmanager
    def failing(**kw: Any) -> Iterator[FakeSession]:
        raise exc
        yield FakeSession([])  # pragma: no cover

    with committed_db() as s:
        conn = Connection(connector_id="dkb", label="t", fields={"login": "demo"})
        s.add(conn)
        s.commit()
        conn_id = conn.id
    rt = SyncRuntime(
        committed_db, {"dkb": connector(failing)}, approval_timeout=1, poll_interval=0.01
    )
    run_id = rt.start(conn_id, {"pin": "98765"})
    rt.join(run_id, 5)
    with committed_db() as s:
        row = s.scalar(select(SyncRun).where(SyncRun.id == run_id))
        assert row is not None and row.status == "failed"
        assert row.error == message
        assert SENTINEL not in f"{row.error}{row.message}"
    assert SENTINEL not in caplog.text


@pytest.mark.parametrize(
    ("exc", "message"),
    [
        (
            FinTSClientTemporaryAuthError("locked"),
            (
                "DKB has temporarily locked the login (too many attempts?) "
                "- unlock it in the DKB app or online banking"
            ),
        ),
        (
            FinTSSCARequiredError("sca"),
            "DKB requires a strong authentication that was not completed",
        ),
    ],
)
def test_lock_and_sca_errors_mapped(exc: Exception, message: str) -> None:
    @contextmanager
    def failing(**kw: Any) -> Iterator[FakeSession]:
        raise exc
        yield FakeSession([])  # pragma: no cover

    with pytest.raises(SyncError) as err:
        run(connector(failing), Sink())
    assert str(err.value) == message
