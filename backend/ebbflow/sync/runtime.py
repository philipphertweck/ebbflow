import logging
import threading
import time
import traceback
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import delete, update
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


def _unexpected(exc: BaseException) -> str:
    # Type only: the message of driver errors (SQL, row values) or bank errors can carry data.
    return f"Unexpected error: {type(exc).__name__}"


def _log_failure(what: str, exc: BaseException) -> None:
    # Type and stack frames, never str(exc) (SQLAlchemy errors embed statement and parameters).
    log.error(
        "%s: %s\n%s", what, type(exc).__name__, "".join(traceback.format_tb(exc.__traceback__))
    )


def _duration(seconds: float) -> str:
    if seconds >= 60 and seconds % 60 == 0:
        minutes = int(seconds // 60)
        return f"{minutes} minute" + ("" if minutes == 1 else "s")
    return f"{seconds:g} second" + ("" if seconds == 1 else "s")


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
                raise ChallengeTimeout(f"No approval within {_duration(rt._approval_timeout)}")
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
        live.answered.wait(rt._approval_timeout)
        with rt._lock:
            live.awaiting_input = False
            answer = live.answer
        if answer is None:
            raise ChallengeTimeout(f"No answer within {_duration(rt._approval_timeout)}")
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
        self._threads: dict[int, threading.Thread] = {}  # kept after finish, for join()

    def start(self, connection_id: int, secrets: dict[str, str]) -> int:
        with self._lock, self._sf() as session:
            connection = session.get(Connection, connection_id)
            if connection is None or connection.connector_id not in self._connectors:
                raise LookupError(f"unknown connection or connector: {connection_id}")
            if any(v.connection_id == connection_id for v in self._live.values()):
                raise SyncAlreadyRunning(f"connection {connection_id} is already syncing")
            # Single worker: _live is authoritative. An active row without a live run is a leftover
            # (mark_interrupted failed at startup, or the final writes failed); don't block on it.
            session.execute(
                update(SyncRun)
                .where(SyncRun.connection_id == connection_id, SyncRun.status.in_(_ACTIVE))
                .values(
                    status=SyncStatus.FAILED.value,
                    error="Interrupted: the backend restarted",
                    finished_at=datetime.now(UTC),
                )
            )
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
            self._threads[run_id] = live.thread
            try:
                live.thread.start()
            except BaseException:
                self._live.pop(run_id, None)
                self._threads.pop(run_id, None)
                for value in secrets.values():
                    scrubber.unregister(value)
                self._set_status(run_id, SyncStatus.FAILED, None, "Could not start sync", True)
                raise
            return run_id

    def delete(self, connection_id: int) -> None:
        # Same lock as start(): either the delete wins (start gets LookupError) or the run is live.
        with self._lock, self._sf() as session:
            if any(v.connection_id == connection_id for v in self._live.values()):
                raise SyncAlreadyRunning(f"connection {connection_id} is syncing")
            # Core delete: the database cascades remove accounts, transactions, snapshots, runs.
            result = session.execute(delete(Connection).where(Connection.id == connection_id))
            if result.rowcount == 0:  # type: ignore[attr-defined]
                raise LookupError(f"unknown connection: {connection_id}")
            session.commit()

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
            thread = self._threads.get(run_id)
        if thread is not None:
            thread.join(timeout)

    def _set_status(
        self,
        run_id: int,
        status: SyncStatus,
        message: str | None,
        error: str | None = None,
        finished: bool = False,
        result: dict[str, Any] | None = None,
    ) -> None:
        values: dict[str, object] = {
            "status": status.value,
            "message": None if message is None else scrubber.scrub(message),
            "error": None if error is None else scrubber.scrub(error),
        }
        if result is not None:
            notes = [
                {
                    "code": note["code"],
                    "text": scrubber.scrub(note["text"]),
                    "params": {
                        k: scrubber.scrub(v) if isinstance(v, str) else v
                        for k, v in note["params"].items()
                    },
                }
                for note in result["notes"]
            ]
            values["result"] = {**result, "notes": notes}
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
        result = None
        try:
            with self._sf() as session:
                sink = DbSink(session, connection_id)

                def since(external_id: str) -> date:
                    return since_for(session, sink.account_id(external_id), date.today())

                try:
                    connector.sync(credentials, since, sink, _Challenge(self, run_id, live))
                    status, message = SyncStatus.DONE, sink.summary()
                    result = sink.result()
                except SyncError as exc:
                    error = scrubber.scrub(str(exc))
                except Exception as exc:  # noqa: BLE001 - logged by _log_failure
                    _log_failure(f"sync run {run_id} failed unexpectedly", exc)
                    error = _unexpected(exc)
        except Exception as exc:  # noqa: BLE001 - logged by _log_failure
            _log_failure(f"sync run {run_id} failed unexpectedly", exc)
            status, message = SyncStatus.FAILED, None
            error = _unexpected(exc)
        finally:
            with self._lock:  # before the final write, so a client seeing "done" can restart
                self._live.pop(run_id, None)
            try:
                try:
                    self._set_status(run_id, status, message, error, True, result)
                except Exception as exc:  # noqa: BLE001 - logged by _log_failure
                    _log_failure(f"could not store final status of sync run {run_id}", exc)
                    self._set_status(
                        run_id, SyncStatus.FAILED, None, "Could not store result", True
                    )
            except Exception as exc:  # noqa: BLE001 - logged by _log_failure
                _log_failure(f"could not mark sync run {run_id} as failed", exc)
            finally:
                for value in secret_values:
                    scrubber.unregister(value)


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
