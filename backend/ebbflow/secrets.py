import logging
import threading
from collections.abc import Callable
from typing import Any


class SecretScrubber:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._values: dict[str, int] = {}

    def register(self, value: str) -> None:
        with self._lock:
            self._values[value] = self._values.get(value, 0) + 1

    def unregister(self, value: str) -> None:
        with self._lock:
            count = self._values.get(value, 0) - 1
            if count > 0:
                self._values[value] = count
            else:
                self._values.pop(value, None)

    def scrub(self, text: str) -> str:
        with self._lock:
            values = list(self._values)
        # Longest first so a secret containing another is fully replaced.
        for v in sorted(values, key=len, reverse=True):
            if len(v) >= 4:
                text = text.replace(v, "***")
        return text


scrubber = SecretScrubber()


_formatter = logging.Formatter()


def _scrubbing_factory(old: Callable[..., logging.LogRecord]) -> Callable[..., logging.LogRecord]:
    def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = old(*args, **kwargs)
        try:
            rendered = record.getMessage()
            scrubbed = scrubber.scrub(rendered)
            # unchanged: keep msg/args, uvicorn's AccessFormatter needs the args tuple
            if scrubbed != rendered:
                record.msg = scrubbed
                record.args = None
        except Exception:  # noqa: BLE001  fail closed: never raise, never keep raw msg/args
            try:
                record.msg = scrubber.scrub(f"{record.msg!s} (unformattable args: {record.args!r})")
            except Exception:  # noqa: BLE001
                try:
                    record.msg = scrubber.scrub(str(record.msg))
                except Exception:  # noqa: BLE001
                    record.msg = "<unprintable log message>"
            record.args = None
        if record.exc_info and record.exc_info[0] is not None:
            record.exc_text = scrubber.scrub(_formatter.formatException(record.exc_info))
            record.exc_info = None
        if record.stack_info:
            record.stack_info = scrubber.scrub(record.stack_info)
        return record

    factory._ebbflow_scrubbing = True  # type: ignore[attr-defined]
    return factory


def install_log_scrubbing() -> None:
    """Scrub at record creation so no logger, handler or formatter can bypass it. Idempotent."""
    current = logging.getLogRecordFactory()
    if not getattr(current, "_ebbflow_scrubbing", False):
        logging.setLogRecordFactory(_scrubbing_factory(current))
