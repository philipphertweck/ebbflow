import logging
import threading
import time
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.connectors.base import ChallengeTimeout, Connector, SyncError
from ebbflow.domain import SyncStatus
from ebbflow.models.banking import Connection, SyncRun
from ebbflow.secrets import scrubber
from ebbflow.storage import since_for
from ebbflow.sync.sink import DbSink

log = logging.getLogger(__name__)

_ACTIVE = [
    SyncStatus.RUNNING.value,
    SyncStatus.AWAITING_APPROVAL.value,
    SyncStatus.AWAITING_INPUT.value,
]


class SyncAlreadyRunning(Exception):
    pass


class NoPendingQuestion(Exception):
    pass


class _Live:
    def __init__(self, connection_id: int) -> None:
        self.connection_id = connection_id
        self.thread: threading.Thread | None = None
        self.awaiting_input = False
        self.answer: str | None = None
        self.answered = threading.Event()


class _Challenge:
    def __init__(self, runtime: "SyncRuntime", run_id: int, live: _Live) -> None:
        self._runtime = runtime
        self._run_id = run_id
        self._live = live

    def await_approval(self, message: str, is_approved: Callable[[], bool]) -> None:
        rt = self._runtime
        rt._set_status(self._run_id, SyncStatus.AWAITING_APPROVAL, message)
        deadline = time.monotonic() + rt._approval_timeout
        while not is_approved():
            if time.monotonic() >= deadline:
                raise ChallengeTimeout("No approval within 5 minutes")
            time.sleep(rt._poll_interval)
        rt._set_status(self._run_id, SyncStatus.RUNNING, None)

    def ask(self, message: str) -> str:
        rt = self._runtime
        live = self._live
        with rt._lock:
            live.answer = None
            live.answered.clear()
            live.awaiting_input = True
        rt._set_status(self._run_id, SyncStatus.AWAITING_INPUT, message)
        got = live.answered.wait(rt._approval_timeout)
        with rt._lock:
            live.awaiting_input = False
            answer = live.answer
        if not got or answer is None:
            raise ChallengeTimeout("No answer within 5 minutes")
        rt._set_status(self._run_id, SyncStatus.RUNNING, None)
        return answer


class SyncRuntime:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        connectors: Mapping[str, Connector],
        approval_timeout: float,
        poll_interval: float,
    ) -> None:
        self._sf = session_factory
        self._connectors = connectors
        self._approval_timeout = approval_timeout
        self._poll_interval = poll_interval
        self._lock = threading.Lock()
        self._live: dict[int, _Live] = {}  # run id -> live state

    def start(self, connection_id: int, secrets: dict[str, str]) -> int:
        with self._lock, self._sf() as session:
            connection = session.get(Connection, connection_id)
            if connection is None or connection.connector_id not in self._connectors:
                raise LookupError(f"unknown connection or connector: {connection_id}")
            busy = session.scalar(
                select(SyncRun.id)
                .where(SyncRun.connection_id == connection_id, SyncRun.status.in_(_ACTIVE))
                .limit(1)
            )
            if busy is not None or any(
                v.connection_id == connection_id for v in self._live.values()
            ):
                raise SyncAlreadyRunning(f"connection {connection_id} is already syncing")
            run = SyncRun(connection_id=connection_id, status=SyncStatus.RUNNING.value)
            session.add(run)
            session.commit()
            run_id = run.id
            connector = self._connectors[connection.connector_id]
            credentials = {**connection.fields, **secrets}
            for value in secrets.values():
                scrubber.register(value)
            live = _Live(connection_id)
            live.thread = threading.Thread(
                target=self._run,
                args=(run_id, connection_id, connector, credentials, list(secrets.values()), live),
                daemon=True,
                name=f"sync-{run_id}",
            )
            self._live[run_id] = live
            live.thread.start()
            return run_id

    def answer(self, run_id: int, text: str) -> None:
        with self._lock:
            live = self._live.get(run_id)
            if live is None or not live.awaiting_input:
                raise NoPendingQuestion(f"run {run_id} has no pending question")
            live.answer = text
            live.awaiting_input = False
            live.answered.set()

    def join(self, run_id: int, timeout: float) -> None:
        with self._lock:
            live = self._live.get(run_id)
        if live is not None and live.thread is not None:
            live.thread.join(timeout)

    def _set_status(
        self,
        run_id: int,
        status: SyncStatus,
        message: str | None,
        error: str | None = None,
        finished: bool = False,
    ) -> None:
        values: dict[str, object] = {"status": status.value, "message": message, "error": error}
        if finished:
            values["finished_at"] = datetime.now(UTC)
        with self._sf() as session:
            session.execute(update(SyncRun).where(SyncRun.id == run_id).values(**values))
            session.commit()

    def _run(
        self,
        run_id: int,
        connection_id: int,
        connector: Connector,
        credentials: dict[str, str],
        secret_values: list[str],
        live: _Live,
    ) -> None:
        status, message, error = SyncStatus.FAILED, None, None
        try:
            with self._sf() as session:
                sink = DbSink(session, connection_id)

                def since(external_id: str) -> date:
                    return since_for(session, sink.account_id(external_id), date.today())

                try:
                    connector.sync(credentials, since, sink, _Challenge(self, run_id, live))
                    status, message = SyncStatus.DONE, sink.summary()
                except SyncError as exc:
                    error = scrubber.scrub(str(exc))
                except Exception as exc:
                    log.exception("sync run %s failed unexpectedly", run_id)
                    error = f"Unexpected error: {scrubber.scrub(str(exc))}"
        except Exception as exc:
            log.exception("sync run %s failed unexpectedly", run_id)
            status, message = SyncStatus.FAILED, None
            error = f"Unexpected error: {scrubber.scrub(str(exc))}"
        finally:
            try:
                self._set_status(run_id, status, message, error, finished=True)
            finally:
                for value in secret_values:
                    scrubber.unregister(value)
                with self._lock:
                    self._live.pop(run_id, None)


def mark_interrupted(session_factory: sessionmaker[Session]) -> int:
    with session_factory() as session:
        result = session.execute(
            update(SyncRun)
            .where(SyncRun.status.in_(_ACTIVE))
            .values(
                status=SyncStatus.FAILED.value,
                error="Interrupted: the backend restarted",
                finished_at=datetime.now(UTC),
            )
        )
        session.commit()
        return result.rowcount  # type: ignore[attr-defined,no-any-return]
