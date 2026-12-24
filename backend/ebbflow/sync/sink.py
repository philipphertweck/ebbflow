from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ebbflow.categorize import recategorize
from ebbflow.domain import AccountInfo, PositionRow, TransactionRow
from ebbflow.keys import assign_keys
from ebbflow.models.banking import Account, Connection
from ebbflow.storage import (
    correct_transactions,
    replace_positions,
    store_balance,
    store_transactions,
    upsert_account,
)

# Connectors whose transaction ids are unique and stable; other keys are partly made of texts.
_CORRECTABLE = {"trade_republic"}


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


class DbSink:
    def __init__(self, session: Session, connection_id: int) -> None:
        self._session = session
        self._connection_id = connection_id
        self._account_ids: dict[str, int] = {}
        self._infos: list[AccountInfo] = []
        self._new_transactions = 0
        self._corrected = 0
        self._removed_splits = 0
        self._notes: list[dict[str, Any]] = []

    def account(self, info: AccountInfo) -> None:
        account = upsert_account(self._session, self._connection_id, info)
        self._account_ids[info.external_id] = account.id
        self._infos.append(info)
        self._session.commit()

    def balance(self, external_id: str, day: date, amount: Decimal) -> None:
        store_balance(self._session, self._account_ids[external_id], day, amount)
        self._session.commit()

    def transactions(self, external_id: str, rows: list[TransactionRow], available: bool) -> None:
        account_id = self._account_ids[external_id]
        keyed = assign_keys(rows)
        connection = self._session.get(Connection, self._connection_id)
        assert connection is not None
        if connection.connector_id in _CORRECTABLE:
            corrected, removed = correct_transactions(self._session, account_id, keyed)
            self._corrected += corrected
            self._removed_splits += removed
        self._new_transactions += store_transactions(self._session, account_id, keyed)
        account = self._session.get(Account, account_id)
        assert account is not None
        account.transactions_available = available
        self._session.commit()
        # shortcut: a full pass over all rows per account; limit it to the new rows if syncs
        # get slow.
        recategorize(self._session)
        self._session.commit()

    def positions(self, external_id: str, rows: list[PositionRow]) -> None:
        replace_positions(self._session, self._account_ids[external_id], rows)
        self._session.commit()

    def note(self, code: str, text: str, **params: str | int) -> None:
        self._notes.append({"code": code, "text": text, "params": params})

    def account_id(self, external_id: str) -> int | None:
        if external_id in self._account_ids:
            return self._account_ids[external_id]
        # A connector may ask for the window before announcing the account.
        return self._session.scalar(
            select(Account.id).where(
                Account.connection_id == self._connection_id, Account.external_id == external_id
            )
        )

    def result(self) -> dict[str, Any]:
        """The facts of the sync, for the frontend to word in the user's language."""
        return {
            "accounts": len(self._infos),
            "new_transactions": self._new_transactions,
            "corrected_transactions": self._corrected,
            "removed_splits": self._removed_splits,
            "balance_only": sum(
                1 for i in self._infos if i.supports_balance and not i.supports_transactions
            ),
            "without_balance": sum(1 for i in self._infos if not i.supports_balance),
            "notes": self._notes,
        }

    def summary(self) -> str:
        r = self.result()
        parts = [
            _plural(r["accounts"], "account"),
            _plural(r["new_transactions"], "new transaction"),
        ]
        if r["corrected_transactions"]:
            parts.append(_plural(r["corrected_transactions"], "corrected transaction"))
        if r["removed_splits"]:
            parts.append(f"{_plural(r['removed_splits'], 'split')} removed (amount changed)")
        if r["balance_only"]:
            parts.append(f"{_plural(r['balance_only'], 'account')} balance only")
        if r["without_balance"]:
            parts.append(f"{_plural(r['without_balance'], 'account')} without balance")
        text = ", ".join(parts)
        if self._notes:
            text += ". " + " ".join(note["text"] for note in self._notes)
        return text
