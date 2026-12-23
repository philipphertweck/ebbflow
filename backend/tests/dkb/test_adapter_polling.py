import logging
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar

import pytest
from fints.client import FinTS3PinTanClient, FinTSOperations, NeedTANResponse
from fints.exceptions import FinTSClientPINError, FinTSConnectionError, FinTSDialogInitError
from fints.models import SEPAAccount
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.config import Settings
from ebbflow.connectors.base import ChallengeTimeout, SyncError
from ebbflow.connectors.dkb import adapter
from ebbflow.connectors.dkb.connector import DkbConnector
from ebbflow.models.banking import Account, BalanceSnapshot, Connection, SyncRun
from ebbflow.sync.runtime import SyncRuntime


class Need(NeedTANResponse):  # type: ignore[misc]  # fints is untyped (Any)
    def __init__(self, decoupled: bool = True) -> None:  # skip challenge parsing
        self.decoupled = decoupled


IBAN = "DE00000000000000000001"
IBAN2 = "DE00000000000000000002"
SEPA = SEPAAccount(IBAN, "DEMODEXXXXX", "123", None, "12030000")
SEPA2 = SEPAAccount(IBAN2, "DEMODEXXXXX", "456", None, "12030000")
SENTINEL = "PARAM-SENTINEL-4711"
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
    two_accounts = False
    reject_iban = IBAN
    # operation -> (code, text): the fake bank answers it with that 9xxx and a fall-through result
    reject: ClassVar[dict[str, tuple[str, str]]] = {}
    setup_codes: ClassVar[list[tuple[str, str]]] = []
    setup_error: ClassVar[Exception | None] = None
    media_required = False
    preselected: ClassVar[str | None] = None
    media: ClassVar[Any] = []  # what get_tan_media() returns as list; None = no HITAB segment

    def __init__(self, blz: str, login: str, pin: str, url: str, **kw: Any) -> None:
        self.args = (blz, login, pin, url, kw)
        self.init_tan_response: Any = None
        self.polls = 0
        self.issued: list[Any] = []
        self.calls: list[str] = []
        self.in_dialog = False
        self.mech: str | None = None
        self.selected_tan_medium: str | None = FakeClient.preselected
        self.bpd = SimpleNamespace(find_segment_first=lambda _n: None)
        FakeClient.instances.append(self)

    def fetch_tan_mechanisms(self) -> str:
        for code, text in FakeClient.setup_codes:
            self.fire(code, text)
        if FakeClient.setup_error is not None:
            raise FakeClient.setup_error
        return "999"

    def get_tan_mechanisms(self) -> dict[str, Any]:
        return {"940": SimpleNamespace(name="DKB App", decoupled_max_poll_number=60)}

    def set_tan_mechanism(self, sf: str) -> None:
        self.mech = sf

    def _process_response(self, dialog: Any, segment: Any, response: Any) -> None:
        """The library hook every response line passes, internal sends included."""

    def fire(self, code: str, text: str) -> None:
        self._process_response(
            None, None, SimpleNamespace(code=code, text=text, parameters=[SENTINEL])
        )

    def reject_if(self, op: str) -> None:
        if op in FakeClient.reject:
            self.fire(*FakeClient.reject[op])

    def is_tan_media_required(self) -> bool:
        return FakeClient.media_required

    def get_tan_media(self) -> Any:
        # Like the library: reuses a standing dialog, else opens its own (a second push), and
        # answers early while the init challenge is still stored.
        self.calls.append("get_tan_media" if self.in_dialog else "get_tan_media_new_dialog")
        if isinstance(self.init_tan_response, NeedTANResponse):
            return "ALL_ACTIVE", []
        self.reject_if("get_tan_media")
        return None if FakeClient.media is None else ("usage", FakeClient.media)

    def set_tan_medium(self, medium: Any) -> None:
        assert not self.in_dialog, "Cannot change TAN medium with a standing dialog"
        self.selected_tan_medium = medium.tan_medium_name

    def __enter__(self) -> None:
        self.calls.append("enter")
        self.in_dialog = True
        if self.init_polls:
            self.init_tan_response = Need(self.decoupled)
            self.pending = self.init_polls

    def __exit__(self, *a: object) -> None:
        self.calls.append("exit")
        self.in_dialog = False

    def send_tan(self, resp: Any, tan: Any) -> Any:
        assert tan is None
        self.calls.append("send_tan")
        assert not self.issued or resp is self.issued[-1]  # the stored response is polled next
        left = getattr(resp, "left", 2) - 1
        if left <= 0:
            self.reject_if("send_tan")
        if left > 0:
            new = Need()
            new.left = left
            self.issued.append(new)
            return new
        return FakeClient.xml_result if FakeClient.xml_result is not None else []

    def get_information(self) -> dict[str, Any]:
        accounts = [
            {
                "iban": iban,
                "account_number": number,
                "type": 1,
                "currency": "EUR",
                "product_name": "Demo Girokonto",
                "supported_operations": FakeClient.ops,
            }
            for iban, number in ([(IBAN, "123")] + ([(IBAN2, "456")] * FakeClient.two_accounts))
        ]
        return {"accounts": accounts}

    def get_sepa_accounts(self) -> list[SEPAAccount]:
        return [SEPA, SEPA2] if FakeClient.two_accounts else [SEPA]

    def get_transactions_xml(self, a: SEPAAccount, s: date, e: date) -> Any:
        self.calls.append("get_transactions_xml")
        result = ([(FIX / "statement.camt052.xml").read_bytes()], [b"<pending/>"])
        if FakeClient.tx_polls:
            FakeClient.tx_polls = 0
            need = Need()
            need.left = 1
            FakeClient.xml_result = result
            return need
        return result

    def get_balance(self, a: SEPAAccount) -> Any:
        if "get_balance" in FakeClient.reject:
            self.reject_if("get_balance")
            return None
        return SimpleNamespace(amount=SimpleNamespace(amount=Decimal("5.00")))

    def get_transactions(
        self, a: SEPAAccount, s: date, e: date, include_pending: bool = False
    ) -> Any:
        assert include_pending is False
        self.calls.append("get_transactions")
        if "get_transactions" in FakeClient.reject and a.iban == FakeClient.reject_iban:
            self.reject_if("get_transactions")
            return []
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
    FakeClient.two_accounts = False
    FakeClient.reject = {}
    FakeClient.setup_codes = []
    FakeClient.setup_error = None
    FakeClient.reject_iban = IBAN
    FakeClient.media_required = False
    FakeClient.media = []
    FakeClient.preselected = None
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


def test_rejected_transactions_fail_without_bank_parameters() -> None:
    FakeClient.init_polls = 0
    FakeClient.reject = {"get_transactions": ("9210", "Konto gesperrt")}
    with open_it(lambda _m, _p: None) as s:
        [a] = s.accounts()
        with pytest.raises(SyncError) as err:
            s.transactions(a, date(2026, 1, 1), date(2026, 1, 2))
    assert str(err.value) == "DKB rejected the request: 9210 Konto gesperrt"
    assert SENTINEL not in str(err.value)


def test_rejected_balance_fails() -> None:
    FakeClient.init_polls = 0
    FakeClient.reject = {"get_balance": ("9800", "Auftrag abgelehnt")}
    with open_it(lambda _m, _p: None) as s:
        [a] = s.accounts()
        with pytest.raises(SyncError, match="rejected the request: 9800 Auftrag abgelehnt"):
            s.balance(a)


def test_declined_approval_during_transactions_fails() -> None:
    FakeClient.init_polls = 0
    FakeClient.tx_polls = 1
    FakeClient.reject = {"send_tan": ("9050", "TAN abgelehnt")}
    _, approve = approve_collector()
    with open_it(approve) as s:
        [a] = s.accounts()
        with pytest.raises(SyncError, match="rejected the request: 9050 TAN abgelehnt"):
            s.transactions(a, date(2026, 1, 1), date(2026, 1, 2))


def test_declined_approval_at_login_fails() -> None:
    FakeClient.reject = {"send_tan": ("9050", "TAN abgelehnt")}
    _, approve = approve_collector()
    with pytest.raises(SyncError, match="rejected the request: 9050"), open_it(approve):
        pass


def test_rejection_reports_last_code_truncated_and_ignores_warnings() -> None:
    FakeClient.init_polls = 0
    with open_it(lambda _m, _p: None) as s:
        client = FakeClient.instances[0]
        client.fire("3050", "UPD nicht mehr aktuell")  # a warning is not a rejection
        assert s.accounts()
        client.fire("9050", "Die Nachricht enthaelt Fehler")
        client.fire("9210", "x" * 500)
        with pytest.raises(SyncError) as err:
            s.max_history_days()
            [a] = s.accounts()
            s.balance(a)
    assert str(err.value) == "DKB rejected the request: 9210 " + "x" * 200


def test_rejected_transactions_keep_earlier_accounts_stored(
    committed_db: sessionmaker[Session],
) -> None:
    FakeClient.init_polls = 0
    FakeClient.two_accounts = True
    FakeClient.reject_iban = IBAN2
    FakeClient.reject = {"get_transactions": ("9210", "Konto gesperrt")}
    with committed_db() as s:
        conn = Connection(connector_id="dkb", label="t", fields={"login": "demo"})
        s.add(conn)
        s.commit()
        conn_id = conn.id
    connector = DkbConnector(Settings(fints_product_id="P", enable_demo_connector=False))
    rt = SyncRuntime(committed_db, {"dkb": connector}, approval_timeout=1, poll_interval=0.01)
    run_id = rt.start(conn_id, {"pin": "12345"})
    rt.join(run_id, 5)
    with committed_db() as s:
        run = s.get(SyncRun, run_id)
        assert run is not None
        assert (run.status, run.error) == (
            "failed",
            "DKB rejected the request: 9210 Konto gesperrt",
        )
        assert len(s.scalars(select(Account)).all()) == 2
        assert len(s.scalars(select(BalanceSnapshot)).all()) == 2


class Medium:
    def __init__(self, name: str) -> None:
        self.tan_medium_name = name


def test_no_media_needed_skips_media_lookup() -> None:
    FakeClient.init_polls = 0
    with open_it(lambda _m, _p: None):
        pass
    assert "get_tan_media" not in FakeClient.instances[0].calls


def test_single_medium_is_looked_up_inside_the_standing_dialog_after_the_init_approval() -> None:
    FakeClient.media_required = True
    FakeClient.media = [Medium("iPhone")]
    _, approve = approve_collector()
    with open_it(approve):
        pass
    client = FakeClient.instances[0]
    assert client.selected_tan_medium == "iPhone"
    # one dialog, init approved first, then the lookup, no second dialog or push
    assert client.calls == ["enter", "send_tan", "send_tan", "get_tan_media", "exit"]


def test_stale_init_challenge_is_cleared_before_the_lookup() -> None:
    FakeClient.media_required = True
    FakeClient.media = [Medium("iPhone")]
    _, approve = approve_collector()
    with open_it(approve):
        client = FakeClient.instances[0]
        assert client.init_tan_response is None


@pytest.mark.parametrize("media", [[], None])
def test_no_media_listed_uses_empty_name(media: Any) -> None:
    FakeClient.init_polls = 0
    FakeClient.media_required = True
    FakeClient.media = media
    with open_it(lambda _m, _p: None):
        pass
    assert FakeClient.instances[0].selected_tan_medium == ""


def test_several_media_fail_naming_them() -> None:
    FakeClient.init_polls = 0
    FakeClient.media_required = True
    FakeClient.media = [Medium("iPhone"), Medium("iPad")]
    with pytest.raises(SyncError, match="iPhone, iPad"), open_it(lambda _m, _p: None):
        pass
    assert FakeClient.instances[0].calls == ["enter", "get_tan_media", "exit"]


def test_medium_already_selected_skips_lookup() -> None:
    FakeClient.init_polls = 0
    FakeClient.media_required = True
    FakeClient.media = [Medium("iPhone")]
    FakeClient.preselected = "iPad"
    with open_it(lambda _m, _p: None):
        pass
    assert "get_tan_media" not in FakeClient.instances[0].calls


def test_rejected_media_lookup_reports_the_bank_text() -> None:
    FakeClient.init_polls = 0
    FakeClient.media_required = True
    FakeClient.reject = {"get_tan_media": ("9050", "Nachricht fehlerhaft")}
    with (
        pytest.raises(SyncError, match="rejected the request: 9050 Nachricht"),
        open_it(lambda _m, _p: None),
    ):
        pass


def test_rejection_is_cleared_once_reported() -> None:
    FakeClient.init_polls = 0
    with open_it(lambda _m, _p: None) as s:
        FakeClient.instances[0].fire("9050", "boom")
        with pytest.raises(SyncError, match="9050"):
            s.accounts()
        assert s.accounts()  # a later, healthy operation is not poisoned


def test_rejection_during_a_timed_out_approval_is_reported_not_the_timeout() -> None:
    def approve(_m: str, _p: Callable[[], bool]) -> None:
        FakeClient.instances[0].fire("9050", "TAN abgelehnt")
        raise ChallengeTimeout("No approval within 5 minutes")

    with (
        pytest.raises(SyncError, match="rejected the request: 9050 TAN abgelehnt"),
        open_it(approve),
    ):
        pass


def test_timeout_without_rejection_still_reports_the_timeout() -> None:
    def approve(_m: str, _p: Callable[[], bool]) -> None:
        raise ChallengeTimeout("No approval within 5 minutes")

    with pytest.raises(ChallengeTimeout, match="No approval within"), open_it(approve):
        pass


def test_real_client_records_9xxx_from_internal_responses_before_the_library_reacts() -> None:
    cls = adapter._recording_client(FinTS3PinTanClient)
    client = cls("12030000", "demo", "12345", "https://x.invalid/fints", product_id="P")
    seen: list[tuple[str, str]] = []
    client.on_code = lambda c, t: seen.append((c, t))
    dialog = SimpleNamespace(open=True)
    for code, text in [("3050", "UPD"), ("9800", "Dialog abgebrochen"), ("9078", "x" * 500)]:
        # the fints library handles these without raising; parameters must not be recorded
        client._process_response(
            dialog, None, SimpleNamespace(code=code, text=text, parameters=[SENTINEL])
        )
    assert seen == [("9800", "Dialog abgebrochen"), ("9078", "x" * 200)]
    assert SENTINEL not in repr(seen)
    # a code that makes the library raise is recorded first
    with pytest.raises(FinTSClientPINError):
        client._process_response(
            dialog, None, SimpleNamespace(code="9942", text="PIN", parameters=[])
        )
    assert seen[-1] == ("9942", "PIN")


def test_setup_codes_are_collected_and_do_not_fail_the_run() -> None:
    FakeClient.init_polls = 0
    FakeClient.setup_codes = [("9800", "Dialog abgebrochen")]
    codes: list[tuple[str, str]] = []
    with adapter.open_session(
        "12030000", "https://x.invalid/fints", "demo", "12345", "P", lambda _m, _p: None, codes
    ) as s:
        assert s.accounts()  # a tolerated setup 9xxx is not a rejection
        assert codes == []  # cleared once the dialog is standing


def sync_with_real_adapter() -> None:
    c = DkbConnector(Settings(fints_product_id="P", enable_demo_connector=False))

    class Ch:
        def await_approval(self, _m: str, _p: Callable[[], bool]) -> None:
            raise AssertionError("no approval expected")

    class NoSink:
        def __getattr__(self, _n: str) -> Any:
            raise AssertionError("nothing should be stored")

    c.sync({"login": "demo", "pin": "12345"}, lambda _e: date(2026, 1, 1), NoSink(), Ch())  # type: ignore[arg-type]


PRODUCT_9078 = (
    "DKB has not activated Ebbflow's FinTS product number yet (9078). "
    "New numbers can take days to weeks; try again later."
)


def test_unregistered_product_number_beats_the_hkend_400() -> None:
    FakeClient.setup_codes = [
        ("9800", "Dialog abgebrochen"),
        ("9078", "Dialog abgebrochen  FinTS-Produkt ist nicht registriert."),
    ]
    FakeClient.setup_error = FinTSConnectionError("Bad status code 400")
    with pytest.raises(SyncError) as err:
        sync_with_real_adapter()
    assert str(err.value) == PRODUCT_9078


def test_other_setup_code_is_reported_as_login_rejection() -> None:
    FakeClient.setup_codes = [("9800", "Dialog abgebrochen"), ("9931", "Anmeldename " + "x" * 300)]
    FakeClient.setup_error = FinTSConnectionError("Bad status code 400")
    with pytest.raises(SyncError) as err:
        sync_with_real_adapter()
    assert str(err.value) == "DKB rejected the login: 9931 Anmeldename " + "x" * (200 - 12)


def test_only_generic_9800_is_used_when_nothing_more_specific() -> None:
    FakeClient.setup_codes = [("9800", "Dialog abgebrochen")]
    FakeClient.setup_error = FinTSDialogInitError("init failed")
    with pytest.raises(SyncError) as err:
        sync_with_real_adapter()
    assert str(err.value) == "DKB rejected the login: 9800 Dialog abgebrochen"


def test_bad_status_without_codes_shows_only_the_http_number() -> None:
    FakeClient.setup_error = FinTSConnectionError("Bad status code 503 <secret body>")
    with pytest.raises(SyncError) as err:
        sync_with_real_adapter()
    assert str(err.value) == "Could not reach DKB"
    FakeClient.setup_error = FinTSConnectionError("Bad status code 503")
    with pytest.raises(SyncError) as err:
        sync_with_real_adapter()
    assert str(err.value) == "Could not reach DKB (HTTP 503)"


def test_tolerated_setup_code_does_not_explain_a_later_failure() -> None:
    FakeClient.init_polls = 0
    FakeClient.setup_codes = [("9800", "Dialog abgebrochen")]
    c = DkbConnector(Settings(fints_product_id="P", enable_demo_connector=False))

    class Ch:
        def await_approval(self, _m: str, _p: Callable[[], bool]) -> None:
            raise AssertionError("no approval expected")

    class Boom:
        def account(self, _info: Any) -> None:
            raise FinTSConnectionError("Bad status code 502")

        def note(self, _code: str, _text: str, **params: str | int) -> None:
            pass

    with pytest.raises(SyncError) as err:
        c.sync({"login": "demo", "pin": "12345"}, lambda _e: date(2026, 1, 1), Boom(), Ch())  # type: ignore[arg-type]
    assert str(err.value) == "Could not reach DKB (HTTP 502)"


def test_9078_wins_over_later_segment_level_codes() -> None:
    FakeClient.setup_codes = [("9800", "a"), ("9078", "b"), ("9120", "c")]
    FakeClient.setup_error = FinTSConnectionError("Bad status code 400")
    with pytest.raises(SyncError) as err:
        sync_with_real_adapter()
    assert str(err.value) == PRODUCT_9078


def test_unapproved_init_keeps_the_timeout_despite_a_setup_code() -> None:
    FakeClient.setup_codes = [("9800", "Dialog abgebrochen")]

    def timeout(_m: str, _p: Callable[[], bool]) -> None:
        raise ChallengeTimeout("timeout")

    c = DkbConnector(Settings(fints_product_id="P", enable_demo_connector=False))
    ch = SimpleNamespace(await_approval=timeout)
    with pytest.raises(ChallengeTimeout):
        c.sync({"login": "demo", "pin": "12345"}, lambda _e: date(2026, 1, 1), None, ch)  # type: ignore[arg-type]
