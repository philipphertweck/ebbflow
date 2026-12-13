from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import date, timedelta

from fints.exceptions import (
    FinTSClientPINError,
    FinTSConnectionError,
    FinTSDialogInitError,
    FinTSError,
)

from ebbflow.config import Settings
from ebbflow.connectors.base import ChallengeHandler, Field, SyncError, SyncSink
from ebbflow.connectors.dkb import adapter
from ebbflow.connectors.dkb.adapter import FintsSession
from ebbflow.domain import AccountInfo, kind_from_fints_type

BLZ = "12030000"
URL = "https://fints.dkb.de/fints"
_MIN_PIN = 4  # the log scrubber ignores secrets shorter than this


class DkbConnector:
    id = "dkb"
    name = "DKB"

    def __init__(
        self,
        settings: Settings,
        open_session: Callable[..., AbstractContextManager[FintsSession]] = adapter.open_session,
        today: Callable[[], date] = date.today,
    ) -> None:
        self._settings = settings
        self._open = open_session
        self._today = today
        self.credential_fields = [
            Field("login", "Login name", "text", False),
            Field("pin", "PIN", "password", True),
        ]

    def sync(
        self,
        credentials: dict[str, str],
        since_for: Callable[[str], date],
        sink: SyncSink,
        challenge: ChallengeHandler,
    ) -> None:
        product_id = self._settings.fints_product_id
        if not product_id:
            raise SyncError("FinTS product number not configured")
        pin = credentials.get("pin", "")
        if len(pin) < _MIN_PIN:
            raise SyncError("PIN is too short")
        try:
            with self._open(
                blz=BLZ,
                url=URL,
                login=credentials.get("login", ""),
                pin=pin,
                product_id=product_id,
                approve=challenge.await_approval,
            ) as session:
                self._sync_accounts(session, since_for, sink)
        except SyncError:
            raise
        except (FinTSClientPINError, FinTSDialogInitError):
            raise SyncError("DKB rejected the login (check login name and PIN)") from None
        except FinTSConnectionError:
            raise SyncError("Could not reach DKB") from None
        except FinTSError:  # never echo the text: it may carry request data
            raise SyncError("DKB returned an error") from None

    def _sync_accounts(
        self, session: FintsSession, since_for: Callable[[str], date], sink: SyncSink
    ) -> None:
        today = self._today()
        history = session.max_history_days()
        for acc in session.accounts():
            kind = kind_from_fints_type(acc.fints_type)
            has_tx = acc.supports_mt940 or acc.supports_camt
            name = acc.name or kind.value.replace("_", " ").title()
            sink.account(
                AccountInfo(acc.external_id, name, kind, acc.currency, acc.supports_balance, has_tx)
            )
            if acc.supports_balance:
                amount = session.balance(acc)
                if amount is not None:
                    sink.balance(acc.external_id, today, amount)
            if not has_tx:
                sink.transactions(acc.external_id, [], available=False)
                continue
            start = since_for(acc.external_id)
            if history:
                start = max(start, today - timedelta(days=history))
            sink.transactions(acc.external_id, session.transactions(acc, start, today), True)
