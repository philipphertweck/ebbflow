import logging
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar

import pytest
from fints.client import FinTSOperations, NeedTANResponse
from fints.models import SEPAAccount

from ebbflow.connectors.base import SyncError
from ebbflow.connectors.dkb import adapter


class Need(NeedTANResponse):
    def __init__(self, decoupled: bool = True) -> None:  # skip challenge parsing
        self.decoupled = decoupled


IBAN = "DE00000000000000000001"
SEPA = SEPAAccount(IBAN, "DEMODEXXXXX", "123", None, "12030000")
OPS = {
    FinTSOperations.GET_BALANCE: True,
    FinTSOperations.GET_TRANSACTIONS: True,
    FinTSOperations.GET_TRANSACTIONS_XML: False,
}


FIX = Path(__file__).parent / "fixtures"


class FakeClient:
    instances: ClassVar[list["FakeClient"]] = []
    init_polls = 2
    tx_polls = 0
    decoupled = True
    xml_result: ClassVar[Any] = None
    ops: ClassVar[dict[Any, bool]] = OPS

    def __init__(self, blz: str, login: str, pin: str, url: str, **kw: Any) -> None:
        self.args = (blz, login, pin, url, kw)
        self.init_tan_response: Any = None
        self.polls = 0
        self.issued: list[Any] = []
        self.calls: list[str] = []
        self.mech: str | None = None
        self.bpd = SimpleNamespace(find_segment_first=lambda _n: None)
        FakeClient.instances.append(self)

    def fetch_tan_mechanisms(self) -> str:
        return "999"

    def get_tan_mechanisms(self) -> dict[str, Any]:
        return {"940": SimpleNamespace(name="DKB App", decoupled_max_poll_number=60)}

    def set_tan_mechanism(self, sf: str) -> None:
        self.mech = sf

    def __enter__(self) -> None:
        self.calls.append("enter")
        if self.init_polls:
            self.init_tan_response = Need(self.decoupled)
            self.pending = self.init_polls

    def __exit__(self, *a: object) -> None:
        self.calls.append("exit")

    def send_tan(self, resp: Any, tan: Any) -> Any:
        assert tan is None
        self.calls.append("send_tan")
        assert not self.issued or resp is self.issued[-1]  # the stored response is polled next
        left = getattr(resp, "left", 2) - 1
        if left > 0:
            new = Need()
            new.left = left  # type: ignore[attr-defined]
            self.issued.append(new)
            return new
        return FakeClient.xml_result if FakeClient.xml_result is not None else []

    def get_information(self) -> dict[str, Any]:
        return {
            "accounts": [
                {
                    "iban": IBAN,
                    "account_number": "123",
                    "type": 1,
                    "currency": "EUR",
                    "product_name": "Demo Girokonto",
                    "supported_operations": FakeClient.ops,
                }
            ]
        }

    def get_sepa_accounts(self) -> list[SEPAAccount]:
        return [SEPA]

    def get_transactions_xml(self, a: SEPAAccount, s: date, e: date) -> Any:
        self.calls.append("get_transactions_xml")
        result = ([(FIX / "statement.camt052.xml").read_bytes()], [b"<pending/>"])
        if FakeClient.tx_polls:
            FakeClient.tx_polls = 0
            need = Need()
            need.left = 1  # type: ignore[attr-defined]
            FakeClient.xml_result = result
            return need
        return result

    def get_balance(self, a: SEPAAccount) -> Any:
        return SimpleNamespace(amount=SimpleNamespace(amount=Decimal("5.00")))

    def get_transactions(
        self, a: SEPAAccount, s: date, e: date, include_pending: bool = False
    ) -> Any:
        assert include_pending is False
        self.calls.append("get_transactions")
        if FakeClient.tx_polls:
            FakeClient.tx_polls = 0
            return Need()
        return []


@pytest.fixture(autouse=True)
def fake_client(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeClient.instances = []
    FakeClient.init_polls = 2
    FakeClient.tx_polls = 0
    FakeClient.decoupled = True
    FakeClient.xml_result = None
    FakeClient.ops = OPS
    monkeypatch.setattr(adapter, "FinTS3PinTanClient", FakeClient)


def approve_collector() -> tuple[list[str], Callable[[str, Callable[[], bool]], None]]:
    msgs: list[str] = []

    def approve(msg: str, is_approved: Callable[[], bool]) -> None:
        msgs.append(msg)
        polls = 0
        while not is_approved():
            polls += 1
            assert polls < 10

    return msgs, approve


def open_it(approve: Callable[[str, Callable[[], bool]], None]) -> Any:
    return adapter.open_session(
        "12030000", "https://x.invalid/fints", "demo", "12345", "P", approve
    )


def test_init_approval_polled_then_session_opens() -> None:
    msgs, approve = approve_collector()
    with open_it(approve) as s:
        [a] = s.accounts()
    client = FakeClient.instances[0]
    assert msgs == ["Please approve in the DKB app"]
    assert client.calls.count("send_tan") == 2
    assert client.mech == "940" and client.args[:2] == ("12030000", "demo")
    assert client.args[4]["product_id"] == "P"
    assert (a.external_id, a.name, a.fints_type, a.supports_balance) == (
        IBAN,
        "Demo Girokonto",
        1,
        True,
    )
    assert (a.supports_mt940, a.supports_camt) == (True, False)


def test_second_approval_during_transactions() -> None:
    FakeClient.init_polls = 0
    FakeClient.tx_polls = 1
    tx = SimpleNamespace(
        data={
            "date": date(2026, 1, 2),
            "amount": SimpleNamespace(amount=Decimal("-7.00")),
            "purpose": "second",
        }
    )
    FakeClient.xml_result = [tx]
    msgs, approve = approve_collector()
    with open_it(approve) as s:
        [a] = s.accounts()
        rows = s.transactions(a, date(2026, 1, 1), date(2026, 1, 2))
    assert [(r.amount, r.purpose) for r in rows] == [(Decimal("-7.00"), "second")]
    assert msgs == ["Please approve in the DKB app"]


def test_camt_only_booked_rows_after_approval() -> None:
    FakeClient.init_polls = 0
    FakeClient.tx_polls = 1
    FakeClient.ops = {
        **OPS,
        FinTSOperations.GET_TRANSACTIONS: False,
        FinTSOperations.GET_TRANSACTIONS_XML: True,
    }
    msgs, approve = approve_collector()
    with open_it(approve) as s:
        [a] = s.accounts()
        assert (a.supports_mt940, a.supports_camt) == (False, True)
        rows = s.transactions(a, date(2026, 12, 1), date(2026, 12, 13))
    assert [r.amount for r in rows] == [Decimal("-12.34"), Decimal("2450.00")]  # pending ignored
    assert msgs == ["Please approve in the DKB app"]
    assert "get_transactions" not in FakeClient.instances[0].calls


def test_non_decoupled_tan_raises() -> None:
    FakeClient.decoupled = False
    _, approve = approve_collector()
    with pytest.raises(SyncError, match="TAN type Ebbflow does not support"), open_it(approve):
        pass


def test_fints_debug_logging_suppressed(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    log = logging.getLogger("fints.client")
    log.debug("PIN ?+secret")
    log.warning("response DE00000000000000000099")
    log.error("response DE00000000000000000099")
    assert "secret" not in caplog.text and "DE00000000000000000099" not in caplog.text


def test_approve_returning_without_approval_raises() -> None:
    with pytest.raises(SyncError, match="No approval"), open_it(lambda _m, _p: None):
        pass
