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
from ebbflow.models.banking import Account, BalanceSnapshot, Connection, SyncRun, Transaction
from ebbflow.secrets import install_log_scrubbing
from ebbflow.storage import store_transactions, upsert_account
from ebbflow.sync.runtime import (
    NoPendingQuestion,
    SyncAlreadyRunning,
    SyncRuntime,
    _duration,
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


def join(rt: SyncRuntime, run_id: int) -> None:
    rt.join(run_id, 5)
    thread = rt._threads[run_id]
    assert not thread.is_alive(), "sync thread hung"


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
    join(rt, run_id)
    run = run_row(committed_db, run_id)
    assert run.status == "done"
    assert run.message == "2 accounts, 3 new transactions"
    assert run.result == {
        "accounts": 2,
        "new_transactions": 3,
        "corrected_transactions": 0,
        "removed_splits": 0,
        "balance_only": 0,
        "without_balance": 0,
        "notes": [],
    }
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
        join(rt, run_id)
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
    join(rt, run_id)
    assert run_row(committed_db, run_id).status == "done"


def test_ask_answer_roundtrip(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    fake = FakeConnector(ask_question="Enter TAN")
    rt = make_runtime(fake)
    run_id = rt.start(conn_id, {})
    wait_status(committed_db, run_id, "awaiting_input")
    rt.answer(run_id, "123456")
    join(rt, run_id)
    assert fake.answer_received == "123456"
    assert run_row(committed_db, run_id).status == "done"
    with pytest.raises(NoPendingQuestion):
        rt.answer(run_id, "again")


def test_ask_timeout_fails_run(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    rt = make_runtime(FakeConnector(ask_question="Enter TAN"))
    run_id = rt.start(conn_id, {})
    join(rt, run_id)
    run = run_row(committed_db, run_id)
    assert run.status == "failed"
    assert run.error == "No answer within 0.5 seconds"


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
    join(rt, run_id)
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
    join(rt, run_id)
    join(rt, rt.start(conn_id, {}))  # allowed again once finished


def test_stale_db_row_is_failed_and_does_not_block_start(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    with committed_db() as s:
        stale = SyncRun(connection_id=conn_id, status="running")
        finished = SyncRun(connection_id=conn_id, status="done", message="kept")
        s.add_all([stale, finished])
        s.commit()
        stale_id, finished_id = stale.id, finished.id
    rt = make_runtime(FakeConnector())
    run_id = rt.start(conn_id, {})
    join(rt, run_id)
    assert run_row(committed_db, run_id).status == "done"
    old = run_row(committed_db, stale_id)
    assert (old.status, old.error) == ("failed", "Interrupted: the backend restarted")
    assert old.finished_at is not None
    assert (
        run_row(committed_db, finished_id).status,
        run_row(committed_db, finished_id).message,
    ) == (
        "done",
        "kept",
    )


def test_live_run_still_blocks_even_with_stale_row(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    gate = threading.Event()
    rt = make_runtime(FakeConnector(approval_gate=gate))
    run_id = rt.start(conn_id, {})
    with pytest.raises(SyncAlreadyRunning):
        rt.start(conn_id, {})
    assert run_row(committed_db, run_id).status != "failed"  # the live run was left alone
    gate.set()
    join(rt, run_id)


def test_approval_timeout_message_is_derived() -> None:
    assert _duration(300) == "5 minutes"
    assert _duration(60) == "1 minute"
    assert _duration(0.5) == "0.5 seconds"
    assert _duration(1) == "1 second"


def test_unknown_connection_raises_lookup_error(make_runtime: Callable[..., SyncRuntime]) -> None:
    with pytest.raises(LookupError):
        make_runtime(FakeConnector()).start(12345, {})


def test_failure_keeps_earlier_accounts(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    rt = make_runtime(FakeConnector(fail_on_account=1))
    run_id = rt.start(conn_id, {})
    join(rt, run_id)
    run = run_row(committed_db, run_id)
    assert (run.status, run.error) == ("failed", "boom")
    with committed_db() as s:
        assert len(s.scalars(select(Transaction)).all()) == 2


def test_unexpected_error_is_prefixed(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    rt = make_runtime(FakeConnector(fail_on_account=0, fail_with=ValueError("bad")))
    run_id = rt.start(conn_id, {})
    join(rt, run_id)
    assert run_row(committed_db, run_id).error == "Unexpected error: ValueError"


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
    join(rt, run_id)
    assert run_row(committed_db, run_id).error == "login failed for ***"
    rt2 = make_runtime(FakeConnector(fail_on_account=0, fail_with=ValueError(f"crash {secret}")))
    run2 = rt2.start(conn_id, {"pin": secret})
    join(rt2, run2)
    assert run_row(committed_db, run2).error == "Unexpected error: ValueError"
    with committed_db() as s:
        for table in s.execute(
            text("select tablename from pg_tables where schemaname='public'")
        ).scalars():
            dump = s.execute(text(f'select t::text from "{table}" t')).scalars().all()
            assert not any(secret in row for row in dump), table
    assert secret not in caplog.text
    assert "ValueError" in caplog.text and "fakes.py" in caplog.text  # type + frames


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
        sink.account(info("d", balance=False, tx=False))  # nothing at all: not "balance only"
        sink.transactions("d", [], False)
        sink.note("some_code", "Credit card skipped.", n=2)
        assert sink.summary() == (
            "4 accounts, 1 new transaction, 1 account balance only, "
            "2 accounts without balance. Credit card skipped."
        )
        result = sink.result()
        assert (result["accounts"], result["new_transactions"]) == (4, 1)
        assert (result["balance_only"], result["without_balance"]) == (1, 2)
        assert result["notes"] == [
            {"code": "some_code", "text": "Credit card skipped.", "params": {"n": 2}}
        ]


def test_balance_only_account_persisted(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    rt = make_runtime(FakeConnector(balance_only_last=True))
    run_id = rt.start(conn_id, {})
    join(rt, run_id)
    with committed_db() as s:
        assert len(s.scalars(select(Account)).all()) == 2
        assert len(s.scalars(select(BalanceSnapshot)).all()) == 2


def dump_all(sf: sessionmaker[Session]) -> list[str]:
    with sf() as s:
        out: list[str] = []
        for table in s.execute(
            text("select tablename from pg_tables where schemaname='public'")
        ).scalars():
            out += s.execute(text(f'select t::text from "{table}" t')).scalars().all()
        return out


def test_status_text_is_scrubbed_mid_run_and_after(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    secret = "4711secret"
    rt = make_runtime(FakeConnector(ask_question=f"enter TAN for {secret}", note=f"{secret} note"))
    run_id = rt.start(conn_id, {"pin": secret})
    wait_status(committed_db, run_id, "awaiting_input")
    assert not any(secret in r for r in dump_all(committed_db))
    assert run_row(committed_db, run_id).message == "enter TAN for ***"
    rt.answer(run_id, "1")
    join(rt, run_id)
    assert not any(secret in r for r in dump_all(committed_db))
    assert run_row(committed_db, run_id).message.endswith("*** note")  # type: ignore[union-attr]
    stored = run_row(committed_db, run_id).result
    assert stored is not None
    assert stored["notes"] == [
        {"code": "fake_note", "text": "*** note", "params": {"detail": "*** note"}}
    ]


def test_db_error_does_not_leak_row_values(
    committed_db: sessionmaker[Session],
    conn_id: int,
    make_runtime: Callable[..., SyncRuntime],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    sentinel = "SENTINEL-IBAN-DE00"
    rt = make_runtime(FakeConnector(bad_row_purpose=sentinel))
    run_id = rt.start(conn_id, {})
    join(rt, run_id)
    run = run_row(committed_db, run_id)
    assert run.status == "failed"
    assert (run.error or "").startswith("Unexpected error: ")
    assert run.error == "Unexpected error: DataError"
    assert sentinel not in (run.error or "")
    assert sentinel not in caplog.text  # SQLAlchemy puts statement and parameters in str(exc)
    assert "DataError" in caplog.text


def _counts(sf: sessionmaker[Session], connection_id: int) -> tuple[int, int, int, int]:
    with sf() as s:
        acc = select(Account.id).where(Account.connection_id == connection_id)
        return (
            len(s.scalars(select(Account).where(Account.connection_id == connection_id)).all()),
            len(s.scalars(select(Transaction).where(Transaction.account_id.in_(acc))).all()),
            len(
                s.scalars(select(BalanceSnapshot).where(BalanceSnapshot.account_id.in_(acc))).all()
            ),
            len(s.scalars(select(SyncRun).where(SyncRun.connection_id == connection_id)).all()),
        )


def test_delete_removes_connection_and_all_its_data(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    rt = make_runtime(FakeConnector())
    with committed_db() as s:
        other = Connection(connector_id="fake", label="other", fields={"login": "user2"})
        s.add(other)
        s.commit()
        other_id = other.id
    for cid in (conn_id, other_id):
        run_id = rt.start(cid, {})
        join(rt, run_id)
    assert _counts(committed_db, conn_id) == (2, 3, 2, 1)
    other_before = _counts(committed_db, other_id)
    assert other_before == (2, 3, 2, 1)
    rt.delete(conn_id)
    with committed_db() as s:
        assert s.get(Connection, conn_id) is None
    assert _counts(committed_db, conn_id) == (0, 0, 0, 0)
    assert _counts(committed_db, other_id) == other_before


def test_delete_refused_while_awaiting_approval(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    gate = threading.Event()
    rt = make_runtime(FakeConnector(approval_gate=gate))
    run_id = rt.start(conn_id, {})
    try:
        wait_status(committed_db, run_id, "awaiting_approval")
        with pytest.raises(SyncAlreadyRunning):
            rt.delete(conn_id)
        with committed_db() as s:
            assert s.get(Connection, conn_id) is not None
    finally:
        gate.set()
        join(rt, run_id)


def test_delete_refused_while_awaiting_input(
    committed_db: sessionmaker[Session], conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    rt = make_runtime(FakeConnector(ask_question="Enter TAN"))
    run_id = rt.start(conn_id, {})
    try:
        wait_status(committed_db, run_id, "awaiting_input")
        with pytest.raises(SyncAlreadyRunning):
            rt.delete(conn_id)
        with committed_db() as s:
            assert s.get(Connection, conn_id) is not None
    finally:
        rt.answer(run_id, "123456")
        join(rt, run_id)


def test_delete_unknown_raises_lookup_error(make_runtime: Callable[..., SyncRuntime]) -> None:
    with pytest.raises(LookupError):
        make_runtime(FakeConnector()).delete(987654)


def test_start_after_delete_raises_lookup_error(
    conn_id: int, make_runtime: Callable[..., SyncRuntime]
) -> None:
    rt = make_runtime(FakeConnector())
    rt.delete(conn_id)
    with pytest.raises(LookupError):
        rt.start(conn_id, {})
