"""Thin layer over python-fints. Read-only: accounts, balance, transactions, information only."""

import logging
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Protocol

from fints.client import FinTS3PinTanClient, FinTSOperations, NeedTANResponse

from ebbflow.connectors.base import ChallengeTimeout, SyncError
from ebbflow.connectors.dkb.mapping import rows_from_camt, rows_from_mt940
from ebbflow.connectors.dkb.tan import choose_tan_mechanism
from ebbflow.domain import TransactionRow

# python-fints logs whole FinTS messages at DEBUG (PIN FinTS-escaped, which the exact-match scrubber
# would miss) and bank responses with account data at WARNING/ERROR. Silence it completely.
_fints_log = logging.getLogger("fints")
_fints_log.setLevel(logging.CRITICAL + 1)
_fints_log.propagate = False

APPROVAL_MESSAGE = "Please approve in the DKB app"
_MAX_BANK_TEXT = 200
Approve = Callable[[str, Callable[[], bool]], None]


@dataclass
class FintsAccount:
    external_id: str
    name: str
    fints_type: int | None
    currency: str
    supports_balance: bool
    supports_mt940: bool
    supports_camt: bool
    handle: Any


class FintsSession(Protocol):
    def accounts(self) -> list[FintsAccount]: ...

    def max_history_days(self) -> int | None: ...

    def balance(self, acc: FintsAccount) -> Decimal | None: ...

    def transactions(self, acc: FintsAccount, start: date, end: date) -> list[TransactionRow]: ...


def _recording_client(base: Any) -> Any:
    """`base` plus a hook on _process_response, which every response line passes, internal
    sends (setup, dialog init/end) included. Only code and text, never `parameters`."""

    class Recording(base):  # type: ignore[misc]  # fints is untyped (Any)
        on_code: Callable[[str, str], None] | None = None

        def _process_response(self, dialog: Any, segment: Any, response: Any) -> None:
            code = str(response.code)
            if code.startswith("9") and self.on_code is not None:
                # before super(): it raises on some codes
                self.on_code(code, str(response.text)[:_MAX_BANK_TEXT])
            super()._process_response(dialog, segment, response)

    return Recording


def _no_tan_support() -> SyncError:
    return SyncError("DKB asked for a TAN type Ebbflow does not support")


class _Session:
    def __init__(self, client: Any, approve: Approve) -> None:
        self._client = client
        self._approve = approve
        self._rejection: str | None = None

    def record(self, code: str, text: str) -> None:
        """python-fints swallows most 9xxx errors (the resume functions return []/None), so the
        client hook notes them here once the dialog stands."""
        self._rejection = f"{code} {text}"

    def _check(self) -> None:
        rejection, self._rejection = self._rejection, None  # reported once, not on a later op
        if rejection is not None:
            raise SyncError(f"DKB rejected the request: {rejection}")

    def resolve(self, response: Any) -> Any:
        """Poll a decoupled TAN challenge until approved; returns the resumed result."""
        result = self._resolve(response)
        self._check()
        return result

    def _resolve(self, response: Any) -> Any:
        if not isinstance(response, NeedTANResponse):
            return response
        if not response.decoupled:
            raise _no_tan_support()
        current = [response]

        def poll() -> bool:
            new = self._client.send_tan(current[0], None)  # one status poll per call
            if isinstance(new, NeedTANResponse) and not new.decoupled:
                raise _no_tan_support()
            current[0] = new
            return not isinstance(new, NeedTANResponse)

        try:
            self._approve(APPROVAL_MESSAGE, poll)
        except ChallengeTimeout:
            self._check()  # a recorded 9xxx is the real reason; else the timeout stands
            raise
        self._check()
        if isinstance(current[0], NeedTANResponse):
            raise SyncError("No approval")
        return current[0]

    def select_tan_medium(self) -> None:
        """Mirrors fints.utils.minimal_interactive_cli_bootstrap, but inside the standing dialog
        (a lookup before it would open a second dialog and push a second approval request)."""
        client = self._client
        if client.selected_tan_medium is not None or not client.is_tan_media_required():
            return
        # get_tan_media() answers early while a challenge is stored (fints client.py:1673)
        client.init_tan_response = None
        result = client.get_tan_media()  # None without a HITAB answer, else (usage option, media)
        self._check()
        media = [] if result is None else list(result[1])
        if len(media) > 1:
            names = ", ".join(str(m.tan_medium_name) for m in media)
            raise SyncError(f"DKB offers several TAN media, Ebbflow cannot choose: {names}")
        # set_tan_medium() raises with a standing dialog (client.py:1655), so assign directly;
        # "" is what the library uses when the bank lists none.
        client.selected_tan_medium = str(media[0].tan_medium_name) if media else ""

    def accounts(self) -> list[FintsAccount]:
        info = self._client.get_information()
        sepa = self.resolve(self._client.get_sepa_accounts())
        result: list[FintsAccount] = []
        for a in info["accounts"]:
            number = str(a["account_number"])
            handle = next(
                (
                    s
                    for s in sepa
                    if (s.iban == a["iban"] if a["iban"] else s.accountnumber == number)
                ),
                None,
            )
            ops = a["supported_operations"]
            can = handle is not None
            result.append(
                FintsAccount(
                    external_id=a["iban"] or number,
                    name=a.get("product_name") or "",
                    fints_type=a["type"],
                    currency=a.get("currency") or "EUR",
                    supports_balance=can and bool(ops.get(FinTSOperations.GET_BALANCE)),
                    supports_mt940=can and bool(ops.get(FinTSOperations.GET_TRANSACTIONS)),
                    supports_camt=can and bool(ops.get(FinTSOperations.GET_TRANSACTIONS_XML)),
                    handle=handle,
                )
            )
        return result

    def max_history_days(self) -> int | None:
        # HICAZS (camt) also clamps MT940 accounts. Only the camt parameter (HICAZS1) is typed in python-fints; HIKAZS is not exposed.
        seg = self._client.bpd.find_segment_first("HICAZS")
        days = getattr(getattr(seg, "parameter", None), "storage_duration", None)
        return int(days) if days else None

    def balance(self, acc: FintsAccount) -> Decimal | None:
        bal = self.resolve(self._client.get_balance(acc.handle))
        return None if bal is None else Decimal(bal.amount.amount)

    def transactions(self, acc: FintsAccount, start: date, end: date) -> list[TransactionRow]:
        if acc.supports_mt940:
            result = self.resolve(
                self._client.get_transactions(acc.handle, start, end, include_pending=False)
            )
            return rows_from_mt940(result, acc.currency)
        booked, _pending = self.resolve(self._client.get_transactions_xml(acc.handle, start, end))
        return [row for xml in booked for row in rows_from_camt(xml)]


@contextmanager
def _open(
    blz: str,
    url: str,
    login: str,
    pin: str,
    product_id: str,
    approve: Approve,
    bank_codes: list[tuple[str, str]],
) -> Iterator[FintsSession]:
    client = _recording_client(FinTS3PinTanClient)(blz, login, pin, url, product_id=product_id)
    # Setup and dialog init/end: the library tolerates 9xxx there, so they only explain a failure.
    client.on_code = lambda code, text: bank_codes.append((code, text))
    client.fetch_tan_mechanisms()
    client.set_tan_mechanism(choose_tan_mechanism(client.get_tan_mechanisms()))
    session = _Session(client, approve)
    with client:  # __enter__ returns None; keep using `client`
        client.on_code = session.record  # the standing dialog: a 9xxx fails the operation
        session.resolve(client.init_tan_response)
        session.select_tan_medium()
        bank_codes.clear()  # tolerated setup codes must not explain a later, unrelated failure
        yield session


def open_session(
    blz: str,
    url: str,
    login: str,
    pin: str,
    product_id: str,
    approve: Approve,
    bank_codes: list[tuple[str, str]] | None = None,
) -> AbstractContextManager[FintsSession]:
    """`bank_codes` collects the 9xxx (code, text) the bank sent before the session was ready."""
    return _open(
        blz, url, login, pin, product_id, approve, [] if bank_codes is None else bank_codes
    )
