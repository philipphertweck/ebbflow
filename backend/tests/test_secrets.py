import logging
import threading
from collections.abc import Iterator

import pytest

from ebbflow.main import create_app
from ebbflow.secrets import SecretScrubber, scrubber


def test_scrub_registered_value() -> None:
    s = SecretScrubber()
    s.register("4711pin")
    assert s.scrub("bad pin 4711pin") == "bad pin ***"


def test_unregister() -> None:
    s = SecretScrubber()
    s.register("4711pin")
    s.unregister("4711pin")
    assert s.scrub("4711pin") == "4711pin"


def test_short_values_ignored_and_longest_first() -> None:
    s = SecretScrubber()
    s.register("abc")
    s.register("secret")
    s.register("secretXYZ")
    assert s.scrub("abc secretXYZ") == "abc ***"


def test_concurrent_register_unregister() -> None:
    s = SecretScrubber()
    errors: list[RuntimeError] = []

    def work() -> None:
        try:
            for i in range(500):
                s.register(f"value{i}")
                s.scrub("value1 value2")
                s.unregister(f"value{i}")
        except RuntimeError as e:
            errors.append(e)

    threads = [threading.Thread(target=work) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors


class _ListHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.out: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.out.append(self.format(record))


@pytest.fixture
def late_handler() -> Iterator[_ListHandler]:
    create_app()
    scrubber.register("4711pin")
    h = _ListHandler()  # attached after install, like uvicorn's dictConfig
    root = logging.getLogger()
    root.addHandler(h)
    yield h
    root.removeHandler(h)
    scrubber.unregister("4711pin")


def test_log_record_is_scrubbed(caplog: pytest.LogCaptureFixture) -> None:
    create_app()
    scrubber.register("4711pin")
    try:
        with caplog.at_level(logging.ERROR):
            logging.getLogger("x").error("pin=%s", "4711pin")
        assert "4711pin" not in caplog.text
        assert "***" in caplog.text
    finally:
        scrubber.unregister("4711pin")


def test_child_logger_message_scrubbed_via_late_handler(late_handler: _ListHandler) -> None:
    logging.getLogger("ebbflow.sync").error("pin=%s", "4711pin")
    assert late_handler.out == ["pin=***"]


def test_exception_traceback_scrubbed(late_handler: _ListHandler) -> None:
    try:
        raise ValueError("bad pin 4711pin")
    except ValueError:
        logging.getLogger("ebbflow.sync").exception("failed")
    assert "ValueError" in late_handler.out[0]
    assert "4711pin" not in late_handler.out[0]


def test_install_is_idempotent() -> None:
    create_app()
    first = logging.getLogRecordFactory()
    create_app()
    assert logging.getLogRecordFactory() is first


def test_bad_format_args_are_scrubbed(
    late_handler: _ListHandler, capsys: pytest.CaptureFixture[str]
) -> None:
    log = logging.getLogger("ebbflow.sync")
    log.error("x", "4711pin")  # noqa: PLE1205
    log.error("%d", "4711pin")
    assert "4711pin" not in "".join(late_handler.out)
    assert "4711pin" not in capsys.readouterr().err


def test_unprintable_arg_does_not_crash(late_handler: _ListHandler) -> None:
    class Bad:
        def __str__(self) -> str:
            raise RuntimeError("boom")

        __repr__ = __str__

    logging.getLogger("ebbflow.sync").error("x %s", Bad())
    assert late_handler.out


def test_stack_info_scrubbed(late_handler: _ListHandler) -> None:
    logging.getLogger("ebbflow.sync").error("x", stack_info=True)
    # the test source line below is part of the captured stack
    secret_in_stack = "4711pin"  # noqa: F841
    record = logging.getLogger("ebbflow.sync").makeRecord(
        "n", logging.ERROR, "f", 1, "x", (), None, sinfo="stack 4711pin"
    )
    assert "4711pin" not in (record.stack_info or "")


def test_scrubber_refcount() -> None:
    s = SecretScrubber()
    s.register("4711pin")
    s.register("4711pin")
    s.unregister("4711pin")
    assert s.scrub("pin 4711pin") == "pin ***"
    s.unregister("4711pin")
    assert s.scrub("pin 4711pin") == "pin 4711pin"


def _access_record(*, path: str) -> logging.LogRecord:
    create_app()
    args = ("127.0.0.1:1234", "GET", path, "1.1", 200)
    return logging.getLogger("uvicorn.access").makeRecord(
        "uvicorn.access", logging.INFO, "f", 1, '%s - "%s %s HTTP/%s" %d', args, None
    )


def test_record_without_secret_keeps_args_and_formats_with_uvicorn() -> None:
    from uvicorn.logging import AccessFormatter

    record = _access_record(path="/health")
    assert record.args == ("127.0.0.1:1234", "GET", "/health", "1.1", 200)
    # direct call: a TypeError must fail the test, not vanish into Handler.handleError
    out = AccessFormatter('%(client_addr)s - "%(request_line)s" %(status_code)s').format(record)
    assert 'GET /health HTTP/1.1" 200' in out


def test_record_with_secret_is_collapsed_and_scrubbed() -> None:
    scrubber.register("4711pin")
    try:
        record = _access_record(path="/x?pin=4711pin")
        assert record.args is None
        assert "4711pin" not in record.getMessage()
        assert "***" in record.getMessage()
    finally:
        scrubber.unregister("4711pin")
