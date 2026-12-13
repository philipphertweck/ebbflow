import logging
import threading


class SecretScrubber:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._values: set[str] = set()

    def register(self, value: str) -> None:
        with self._lock:
            self._values.add(value)

    def unregister(self, value: str) -> None:
        with self._lock:
            self._values.discard(value)

    def scrub(self, text: str) -> str:
        with self._lock:
            values = list(self._values)
        # Longest first so a secret containing another is fully replaced.
        for v in sorted(values, key=len, reverse=True):
            if len(v) >= 4:
                text = text.replace(v, "***")
        return text


scrubber = SecretScrubber()


class ScrubbingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = scrubber.scrub(record.getMessage())
        record.args = None
        return True


def _add(target: logging.Filterer) -> None:
    if not any(isinstance(f, ScrubbingFilter) for f in target.filters):
        target.addFilter(ScrubbingFilter())


def install_log_scrubbing() -> None:
    root = logging.getLogger()
    _add(root)
    for h in root.handlers:
        _add(h)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        _add(logging.getLogger(name))
