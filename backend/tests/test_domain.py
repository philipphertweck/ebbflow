import pytest

from ebbflow.domain import AccountKind, kind_from_fints_type


@pytest.mark.parametrize(
    ("code", "kind"),
    [
        (1, AccountKind.CURRENT),
        (9, AccountKind.CURRENT),
        (10, AccountKind.INSTANT_SAVINGS),
        (25, AccountKind.FIXED_TERM),
        (35, AccountKind.DEPOT),
        (65, AccountKind.DEPOT),
        (45, AccountKind.LOAN),
        (55, AccountKind.CREDIT_CARD),
        (75, AccountKind.SAVINGS),
        (99, AccountKind.OTHER),
        (None, AccountKind.OTHER),
    ],
)
def test_kind_from_fints_type(code: int | None, kind: AccountKind) -> None:
    assert kind_from_fints_type(code) == kind
