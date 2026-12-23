import threading
from collections.abc import Callable
from datetime import date
from decimal import Decimal

from ebbflow.connectors.base import ChallengeHandler, Field, SyncError, SyncSink
from ebbflow.domain import AccountInfo, AccountKind, TransactionRow


class FakeConnector:
    """Scriptable connector: `accounts` accounts with `rows_per_account` rows each.

    approval_gate: when given, await_approval completes once the event is set (default: no wait).
    ask_question: when given, calls challenge.ask and stores the reply in `answer_received`.
    fail_on_account: index of the account whose transactions step raises `fail_with`.
    """

    id = "fake"
    name = "Fake"

    def __init__(
        self,
        accounts: int = 2,
        rows_per_account: list[int] | None = None,
        approval_gate: threading.Event | None = None,
        call_approval: bool = False,
        ask_question: str | None = None,
        fail_on_account: int | None = None,
        fail_with: Exception | None = None,
        balance_only_last: bool = False,
        note: str | None = None,
        bad_row_purpose: str | None = None,
    ) -> None:
        self.credential_fields = [
            Field("login", "Login", "text", False),
            Field("pin", "PIN", "password", True),
        ]
        self.accounts = accounts
        self.balance_only_last = balance_only_last
        self.note = note
        self.bad_row_purpose = bad_row_purpose
        self.rows_per_account = rows_per_account or [2, 1][:accounts] + [0] * max(accounts - 2, 0)
        self.approval_gate = approval_gate
        self.call_approval = call_approval or approval_gate is not None
        self.ask_question = ask_question
        self.fail_on_account = fail_on_account
        self.fail_with = fail_with or SyncError("boom")
        self.answer_received: str | None = None
        self.credentials_seen: dict[str, str] = {}
        self.since_seen: dict[str, date] = {}

    def sync(
        self,
        credentials: dict[str, str],
        since_for: Callable[[str], date],
        sink: SyncSink,
        challenge: ChallengeHandler,
    ) -> None:
        self.credentials_seen = dict(credentials)
        if self.call_approval:
            gate = self.approval_gate
            challenge.await_approval(
                "Approve in your banking app", gate.is_set if gate else lambda: True
            )
        if self.ask_question is not None:
            self.answer_received = challenge.ask(self.ask_question)
        for i in range(self.accounts):
            ext = f"acc-{i + 1}"
            sink.account(
                AccountInfo(ext, f"Account {i + 1}", AccountKind.CURRENT, "EUR", True, True)
            )
            self.since_seen[ext] = since_for(ext)
            sink.balance(ext, date(2026, 12, 1), Decimal("100.00"))
            if self.balance_only_last and i == self.accounts - 1:
                continue  # e.g. a fixed-term account: balance only, no transactions call
            if self.fail_on_account == i:
                raise self.fail_with
            rows = [
                TransactionRow(
                    date(2026, 12, 1 + j),
                    None,
                    Decimal(f"-{j + 1}.00"),
                    "EUR",
                    f"Shop {i}",
                    None,
                    f"purchase {i}-{j}",
                    {},
                )
                for j in range(self.rows_per_account[i])
            ]
            if self.bad_row_purpose is not None:
                # 4-letter currency overflows varchar(3) in the DB
                rows = [
                    TransactionRow(
                        date(2026, 12, 1),
                        None,
                        Decimal("-1.00"),
                        "EURO",
                        None,
                        None,
                        self.bad_row_purpose,
                        {},
                    )
                ]
            sink.transactions(ext, rows, True)
        if self.note is not None:
            sink.note("fake_note", self.note, detail=self.note)
