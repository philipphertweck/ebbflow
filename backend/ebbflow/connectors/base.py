from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal, Protocol

from ebbflow.domain import AccountInfo, PositionRow, TransactionRow


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    type: Literal["text", "password"]
    secret: bool


class SyncError(Exception):
    """Carries a user-facing message."""


class ChallengeTimeout(SyncError):
    pass


class ChallengeHandler(Protocol):
    def await_approval(self, message: str, is_approved: Callable[[], bool]) -> None:
        """Poll is_approved until True; raise ChallengeTimeout("No approval within 5 minutes")."""
        ...

    def ask(self, message: str) -> str:
        """Ask the user for input; raise ChallengeTimeout on timeout."""
        ...


class SyncSink(Protocol):
    def account(self, info: AccountInfo) -> None: ...

    def balance(self, external_id: str, day: date, amount: Decimal) -> None: ...

    def transactions(self, external_id: str, rows: list[TransactionRow], available: bool) -> None:
        """Called exactly once per account, last."""
        ...

    def positions(self, external_id: str, rows: list[PositionRow]) -> None:
        """Replaces all positions of a depot account."""
        ...

    def note(self, code: str, text: str, **params: str | int) -> None:
        """A remark for the user: `code` is translated by the frontend, `text` is the fallback."""
        ...


class Connector(Protocol):
    id: str
    name: str
    credential_fields: list[Field]

    def sync(
        self,
        credentials: dict[str, str],
        since_for: Callable[[str], date],
        sink: SyncSink,
        challenge: ChallengeHandler,
    ) -> None: ...
