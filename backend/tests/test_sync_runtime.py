import logging
import threading
import time
from collections.abc import Callable
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.connectors.base import SyncError
from ebbflow.domain import AccountInfo, AccountKind, TransactionRow
from ebbflow.keys import assign_keys
from ebbflow.models.banking import Account, Connection, SyncRun, Transaction
from ebbflow.secrets import install_log_scrubbing
from ebbflow.storage import store_transactions, upsert_account
from ebbflow.sync.runtime import (
    NoPendingQuestion,
    SyncAlreadyRunning,
    SyncRuntime,
    mark_interrupted,
)
from ebbflow.sync.sink import DbSink
from tests.fakes import FakeConnector

install_log_scrubbing()


@pytest.fixture
def conn_id(committed_db: sessionmaker[Session]) -> int:
    with committed_db() as s:
        c = Connection(connector_id="fake", label="t", fields={"login": "user1"})
        s.add(c)
        s.commit()
        return c.id


@pytest.fixture
def make_runtime(committed_db: sessionmaker[Session]) -> Callable[..., SyncRuntime]:
    def make(fake: FakeConnector) -> SyncRuntime:
        return SyncRuntime(committed_db, {"fake": fake}, approval_timeout=0.5, poll_interval=0.01)

    return make


def run_row(sf: sessionmaker[Session], run_id: int) -> SyncRun:
    with sf() as s:
        run = s.get(SyncRun, run_id)
        assert run is not None
        s.expunge(run)
        return run


def wait_status(sf: sessionmaker[Session], run_id: int, status: str) -> None:
    for _ in range(300):
        if run_row(sf, run_id).status == status:
            return
        time.sleep(0.01)
    raise AssertionError(f"status never became {status}")


def test_successful_run_stores_everything_and_summary(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    fake = FakeConnector()
    rt = make_runtime(fake)
    run_id = rt.start(conn_id, {"pin": "1234pin"})
    rt.join(run_id, 5)
    run = run_row(committed_db, run_id)
    assert run.status == "done"
    assert run.message == "2 accounts, 3 new transactions"
    assert run.finished_at is not None
    assert fake.credentials_seen == {"login": "user1", "pin": "1234pin"}
    with committed_db() as s:
        assert len(s.scalars(select(Account)).all()) == 2
        assert len(s.scalars(select(Transaction)).all()) == 3


def test_resync_adds_no_duplicates(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    fake = FakeConnector()
    rt = make_runtime(fake)
    for _ in range(2):
        run_id = rt.start(conn_id, {})
        rt.join(run_id, 5)
    # first run: 365 days back; second: latest booking (2026-12-02) minus 14 days
    assert fake.since_seen["acc-1"] == date(2026, 11, 18)
    assert run_row(committed_db, run_id).message == "2 accounts, 0 new transactions"
    with committed_db() as s:
        assert len(s.scalars(select(Transaction)).all()) == 3


def test_awaiting_approval_status_visible_then_done(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    gate = threading.Event()
    rt = make_runtime(FakeConnector(approval_gate=gate))
    run_id = rt.start(conn_id, {})
    wait_status(committed_db, run_id, "awaiting_approval")
    assert run_row(committed_db, run_id).message == "Approve in your banking app"
    gate.set()
    rt.join(run_id, 5)
    assert run_row(committed_db, run_id).status == "done"


def test_ask_answer_roundtrip(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    fake = FakeConnector(ask_question="Enter TAN")
    rt = make_runtime(fake)
    run_id = rt.start(conn_id, {})
    wait_status(committed_db, run_id, "awaiting_input")
    rt.answer(run_id, "123456")
    rt.join(run_id, 5)
    assert fake.answer_received == "123456"
    assert run_row(committed_db, run_id).status == "done"
    with pytest.raises(NoPendingQuestion):
        rt.answer(run_id, "again")


def test_ask_timeout_fails_run(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    rt = make_runtime(FakeConnector(ask_question="Enter TAN"))
    run_id = rt.start(conn_id, {})
    rt.join(run_id, 5)
    run = run_row(committed_db, run_id)
    assert run.status == "failed"
    assert run.error == "No answer within 5 minutes"


def test_answer_without_question_raises(
    conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    with pytest.raises(NoPendingQuestion):
        make_runtime(FakeConnector()).answer(999, "x")


def test_approval_timeout_fails_run(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    rt = make_runtime(FakeConnector(approval_gate=threading.Event()))
    run_id = rt.start(conn_id, {})
    rt.join(run_id, 5)
    run = run_row(committed_db, run_id)
    assert run.status == "failed"
    assert "No approval" in (run.error or "")


def test_second_start_raises_already_running(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    gate = threading.Event()
    rt = make_runtime(FakeConnector(approval_gate=gate))
    run_id = rt.start(conn_id, {})
    with pytest.raises(SyncAlreadyRunning):
        rt.start(conn_id, {})
    gate.set()
    rt.join(run_id, 5)
    rt.join(rt.start(conn_id, {}), 5)  # allowed again once finished


def test_stale_db_row_blocks_start(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    with committed_db() as s:
        s.add(SyncRun(connection_id=conn_id, status="running"))
        s.commit()
    with pytest.raises(SyncAlreadyRunning):
        make_runtime(FakeConnector()).start(conn_id, {})


def test_unknown_connection_raises_lookup_error(make_runtime: Callable[..., SyncRuntime]) -> None:
    with pytest.raises(LookupError):
        make_runtime(FakeConnector()).start(12345, {})


def test_failure_keeps_earlier_accounts(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    rt = make_runtime(FakeConnector(fail_on_account=1))
    run_id = rt.start(conn_id, {})
    rt.join(run_id, 5)
    run = run_row(committed_db, run_id)
    assert (run.status, run.error) == ("failed", "boom")
    with committed_db() as s:
        assert len(s.scalars(select(Transaction)).all()) == 2


def test_unexpected_error_is_prefixed(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    rt = make_runtime(FakeConnector(fail_on_account=0, fail_with=ValueError("bad")))
    run_id = rt.start(conn_id, {})
    rt.join(run_id, 5)
    assert run_row(committed_db, run_id).error == "Unexpected error: bad"


def test_secret_never_stored(
    committed_db: sessionmaker[Session],
    conn_id: int,
    make_runtime: Callable[..., SyncRuntime],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    secret = "4711secret"
    rt = make_runtime(
        FakeConnector(fail_on_account=1, fail_with=SyncError(f"login failed for {secret}"))
    )
    run_id = rt.start(conn_id, {"pin": secret})
    rt.join(run_id, 5)
    assert run_row(committed_db, run_id).error == "login failed for ***"
    rt2 = make_runtime(FakeConnector(fail_on_account=0, fail_with=ValueError(f"crash {secret}")))
    run2 = rt2.start(conn_id, {"pin": secret})
    rt2.join(run2, 5)
    assert run_row(committed_db, run2).error == "Unexpected error: crash ***"
    with committed_db() as s:
        for table in s.execute(
            text("select tablename from pg_tables where schemaname='public'")
        ).scalars():
            dump = s.execute(text(f'select t::text from "{table}" t')).scalars().all()
            assert not any(secret in row for row in dump), table
    assert secret not in caplog.text
    assert "Traceback" in caplog.text  # the unexpected error was logged, scrubbed


def test_mark_interrupted(committed_db: sessionmaker[Session], conn_id: int) -> None:
    with committed_db() as s:
        s.add_all(
            [
                SyncRun(connection_id=conn_id, status=st)
                for st in ("running", "awaiting_input", "done")
            ]
        )
        s.commit()
    assert mark_interrupted(committed_db) == 2
    with committed_db() as s:
        runs = s.scalars(select(SyncRun).order_by(SyncRun.id)).all()
        assert [r.status for r in runs] == ["failed", "failed", "done"]
        assert runs[0].error == "Interrupted: the backend restarted"
        assert runs[0].finished_at is not None


def test_since_for_resolves_account_not_yet_announced(
    committed_db: sessionmaker[Session], conn_id: int
) -> None:
    with committed_db() as s:
        account = upsert_account(s, conn_id, info("acc-1"))
        store_transactions(s, account.id, assign_keys([row(date(2026, 12, 20))]))
        s.commit()
        assert DbSink(s, conn_id).account_id("acc-1") == account.id
        assert DbSink(s, conn_id).account_id("nope") is None


def info(ext: str, balance: bool = True, tx: bool = True) -> AccountInfo:
    return AccountInfo(ext, "Bank", AccountKind.CURRENT, "EUR", balance, tx)


def row(day: date) -> TransactionRow:
    return TransactionRow(day, None, Decimal("-1.00"), "EUR", None, None, "p", {})


def test_summary_variants(committed_db: sessionmaker[Session], conn_id: int) -> None:
    with committed_db() as s:
        sink = DbSink(s, conn_id)
        assert sink.summary() == "0 accounts, 0 new transactions"
        sink.account(info("a"))
        sink.transactions("a", [row(date(2026, 12, 1))], True)
        assert sink.summary() == "1 account, 1 new transaction"
        sink.account(info("b", tx=False))
        sink.transactions("b", [], False)  # bank refused transactions
        sink.account(info("c", balance=False))
        sink.transactions("c", [], True)
        sink.note("Credit card skipped.")
        assert sink.summary() == (
            "3 accounts, 1 new transaction, 1 account balance only, "
            "1 account without balance. Credit card skipped."
        )
