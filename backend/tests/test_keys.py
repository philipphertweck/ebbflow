import hashlib
from dataclasses import replace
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
    assert assign_keys([_row(bank_id="abc")])[0][0] == "abc|2026-01-02|0"


def test_key_changes_with_amount() -> None:
    assert assign_keys([_row("-5.00")])[0][0] != assign_keys([_row("-5.01")])[0][0]


def test_key_format_is_pinned() -> None:
    # Stored keys must stay stable across releases; changing this value is a breaking change.
    assert (
        assign_keys([_row()])[0][0]
        == "f44d64365378f28998c8cc1929111e0a80ece7cfdbe391bca58ea55bfbc1ba63"
    )


def _on(day: date, bank_id: str, amount: str = "-5.00") -> TransactionRow:
    return replace(_row(amount, bank_id), booking_date=day)


def test_bank_id_key_is_batch_independent() -> None:
    d1, d2 = date(2026, 1, 2), date(2026, 1, 9)
    both = [k for k, _ in assign_keys([_on(d1, "R"), _on(d2, "R")])]
    later = [k for k, _ in assign_keys([_on(d2, "R")])]
    assert both == ["R|2026-01-02|0", "R|2026-01-09|0"]
    assert later == [both[1]]


def test_same_bank_id_same_day_gets_ordinals() -> None:
    d = date(2026, 1, 2)
    keys = [k for k, _ in assign_keys([_on(d, "R"), _on(d, "R", "-9.00"), _on(d, "X")])]
    assert keys == ["R|2026-01-02|0", "R|2026-01-02|1", "X|2026-01-02|0"]


def test_placeholder_bank_ids_fall_back_to_hash() -> None:
    hashed = assign_keys([_row()])[0][0]
    for placeholder in ["NONREF", "nonref", "NOTPROVIDED", "Not Provided", "-", "", "  "]:
        assert assign_keys([_row(bank_id=placeholder)])[0][0] == hashed, placeholder


def test_overlong_bank_id_key_is_hashed_to_64_chars() -> None:
    key = assign_keys([_row(bank_id="R" * 60)])[0][0]
    assert len(key) == 64 and "R" * 60 not in key


def test_reference_containing_separators_does_not_collide() -> None:
    keys = [k for k, _ in assign_keys([_row(bank_id="R"), _row(bank_id="R|2026-01-02|0")])]
    assert keys[0] != keys[1]


def test_overlong_key_hash_is_domain_separated() -> None:
    key = "R" * 60 + "|2026-01-02|0"
    assert (
        assign_keys([_row(bank_id="R" * 60)])[0][0]
        == hashlib.sha256(b"ref\0" + key.encode()).hexdigest()
    )
