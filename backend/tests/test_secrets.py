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
