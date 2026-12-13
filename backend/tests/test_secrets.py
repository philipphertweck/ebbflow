import logging
import threading

import pytest

from ebbflow.main import create_app
from ebbflow.secrets import ScrubbingFilter, SecretScrubber, scrubber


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
    errors: list[Exception] = []

    def work() -> None:
        try:
            for i in range(500):
                s.register(f"value{i}")
                s.scrub("value1 value2")
                s.unregister(f"value{i}")
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=work) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors


def test_log_record_is_scrubbed(caplog: pytest.LogCaptureFixture) -> None:
    create_app()
    create_app()  # idempotent
    assert sum(isinstance(f, ScrubbingFilter) for f in logging.getLogger().filters) == 1
    scrubber.register("4711pin")
    try:
        with caplog.at_level(logging.ERROR):
            logging.getLogger("x").error("pin=%s", "4711pin")
        assert "4711pin" not in caplog.text
        assert "***" in caplog.text
    finally:
        scrubber.unregister("4711pin")
