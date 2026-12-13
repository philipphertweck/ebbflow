from datetime import date
from decimal import Decimal

from ebbflow.domain import TransactionRow
from ebbflow.keys import assign_keys


def _row(amount: str = "-5.00", bank_id: str | None = None) -> TransactionRow:
    return TransactionRow(
        booking_date=date(2026, 1, 2),
        value_date=date(2026, 1, 2),
        amount=Decimal(amount),
        currency="EUR",
        counterparty_name="Shop",
        counterparty_iban=None,
        purpose="Coffee",
        raw={},
        bank_id=bank_id,
    )


def test_identical_same_day_rows_get_distinct_stable_keys() -> None:
    rows = [_row(), _row()]
    first = [k for k, _ in assign_keys(rows)]
    assert first[0] != first[1]
    assert first == [k for k, _ in assign_keys(rows)]


def test_bank_id_wins() -> None:
    assert assign_keys([_row(bank_id="abc")])[0][0] == "abc"


def test_key_changes_with_amount() -> None:
    assert assign_keys([_row("-5.00")])[0][0] != assign_keys([_row("-5.01")])[0][0]


def test_key_format_is_pinned() -> None:
    # Stored keys must stay stable across releases; changing this value is a breaking change.
    assert (
        assign_keys([_row()])[0][0]
        == "f44d64365378f28998c8cc1929111e0a80ece7cfdbe391bca58ea55bfbc1ba63"
    )
