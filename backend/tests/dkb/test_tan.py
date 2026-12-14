from types import SimpleNamespace

import pytest

from ebbflow.connectors.base import SyncError
from ebbflow.connectors.dkb.tan import choose_tan_mechanism


def mech(sf: str, name: str, decoupled: int | None) -> SimpleNamespace:
    return SimpleNamespace(security_function=sf, name=name, decoupled_max_poll_number=decoupled)


def test_prefers_940() -> None:
    m = {"900": mech("900", "A", 5), "940": mech("940", "DKB App", 60)}
    assert choose_tan_mechanism(m) == "940"


def test_single_decoupled_chosen() -> None:
    m = {"920": mech("920", "Push", 60), "910": mech("910", "Sms", None)}
    assert choose_tan_mechanism(m) == "920"


def test_none_decoupled_raises_with_names() -> None:
    m = {"910": mech("910", "Sms", None), "911": mech("911", "Chip", None)}
    with pytest.raises(SyncError, match=r"offers no app approval method.*910.*Sms.*911.*Chip"):
        choose_tan_mechanism(m)


def test_several_decoupled_without_940_raises() -> None:
    m = {"920": mech("920", "A", 5), "921": mech("921", "B", 5)}
    with pytest.raises(SyncError, match="no app approval method"):
        choose_tan_mechanism(m)
