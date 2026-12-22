from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Any


class AccountKind(StrEnum):
    CURRENT = "current"
    CREDIT_CARD = "credit_card"
    INSTANT_SAVINGS = "instant_savings"
    FIXED_TERM = "fixed_term"
    SAVINGS = "savings"
    LOAN = "loan"
    DEPOT = "depot"
    OTHER = "other"


class CategoryKind(StrEnum):
    EXPENSE = "expense"
    INCOME = "income"
    TRANSFER = "transfer"


class SyncStatus(StrEnum):
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    AWAITING_INPUT = "awaiting_input"
    DONE = "done"
    FAILED = "failed"


# FinTS account type ranges (inclusive) -> kind.
_FINTS_RANGES: tuple[tuple[int, int, AccountKind], ...] = (
    (1, 9, AccountKind.CURRENT),
    (10, 19, AccountKind.INSTANT_SAVINGS),
    (20, 29, AccountKind.FIXED_TERM),
    (30, 39, AccountKind.DEPOT),
    (40, 49, AccountKind.LOAN),
    (50, 59, AccountKind.CREDIT_CARD),
    (60, 69, AccountKind.DEPOT),
    (70, 79, AccountKind.SAVINGS),
)


def kind_from_fints_type(code: int | None) -> AccountKind:
    if code is not None:
        for low, high, kind in _FINTS_RANGES:
            if low <= code <= high:
                return kind
    return AccountKind.OTHER


@dataclass(frozen=True)
class AccountInfo:
    external_id: str
    bank_name: str
    kind: AccountKind
    currency: str
    supports_balance: bool
    supports_transactions: bool
    iban: str | None = None  # own IBAN where the external id is not one


@dataclass(frozen=True)
class TransactionRow:
    booking_date: date
    value_date: date | None
    amount: Decimal
    currency: str
    counterparty_name: str | None
    counterparty_iban: str | None
    purpose: str | None
    # Must be JSON-safe: str, int/float, bool, None, list, dict only (no Decimal or date;
    # connectors stringify those).
    raw: dict[str, Any]
    bank_id: str | None = None
    category_hint: str | None = None  # key of a built-in category the connector is sure about
    details_missing: bool = False  # IBAN and purpose could not be read this time
    tax: Decimal | None = None  # withheld and part of amount; negative = refunded, None = unknown


@dataclass(frozen=True)
class PositionRow:
    isin: str
    name: str
    quantity: Decimal
    average_price: Decimal
    price: Decimal | None
    value: Decimal | None
