import re
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import date, timedelta

from fints.exceptions import (
    FinTSClientPINError,
    FinTSClientTemporaryAuthError,
    FinTSConnectionError,
    FinTSDialogInitError,
    FinTSError,
    FinTSSCARequiredError,
)

from ebbflow.config import Settings
from ebbflow.connectors.base import ChallengeHandler, Field, SyncError, SyncSink
from ebbflow.connectors.dkb import adapter
from ebbflow.connectors.dkb.adapter import FintsSession
from ebbflow.domain import AccountInfo, kind_from_fints_type

BLZ = "12030000"
URL = "https://fints.dkb.de/fints"
_MIN_PIN = 4  # the log scrubber ignores secrets shorter than this
_PRODUCT_NOT_REGISTERED = (
    "DKB has not activated Ebbflow's FinTS product number yet (9078). "
    "New numbers can take days to weeks; try again later."
)


def _bank_reason(codes: list[tuple[str, str]]) -> str | None:
    """The bank's reason for a failed login. The generic 9800 only if nothing is more specific."""
    if not codes:
        return None
    if any(c == "9078" for c, _ in codes):  # wins over later segment-level codes
        return _PRODUCT_NOT_REGISTERED
    code, text = next((c for c in reversed(codes) if c[0] != "9800"), codes[-1])
    return f"DKB rejected the login: {code} {text}"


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
        login = credentials.get("login", "")
        if not login:
            raise SyncError("Login name is missing")
        pin = credentials.get("pin", "")
        if len(pin) < _MIN_PIN:
            raise SyncError("PIN is too short")
        codes: list[tuple[str, str]] = []  # the bank's 9xxx from before the session was ready
        try:
            try:
                with self._open(
                    blz=BLZ,
                    url=URL,
                    login=login,
                    pin=pin,
                    product_id=product_id,
                    approve=challenge.await_approval,
                    bank_codes=codes,
                ) as session:
                    self._sync_accounts(session, since_for, sink)
            except (SyncError, FinTSClientTemporaryAuthError, FinTSSCARequiredError):
                raise
            except Exception:
                # The bank's own reason beats python-fints' generic errors (e.g. HKEND's HTTP 400
                # after an aborted dialog).
                if (reason := _bank_reason(codes)) is not None:
                    raise SyncError(reason) from None
                raise
        except SyncError:
            raise
        except FinTSClientTemporaryAuthError:
            raise SyncError(
                "DKB has temporarily locked the login (too many attempts?) "
                "- unlock it in the DKB app or online banking"
            ) from None
        except FinTSSCARequiredError:
            raise SyncError("DKB requires a strong authentication that was not completed") from None
        except (FinTSClientPINError, FinTSDialogInitError):
            raise SyncError("DKB rejected the login (check login name and PIN)") from None
        except FinTSConnectionError as exc:
            # only the number: the rest of the text is not ours to echo
            status = re.fullmatch(r"Bad status code (\d{3})", str(exc))
            raise SyncError(
                f"Could not reach DKB (HTTP {status[1]})" if status else "Could not reach DKB"
            ) from None
        except FinTSError:  # never echo the text: it may carry request data
            raise SyncError("DKB returned an error") from None
        except Exception as exc:
            # Raw python-fints errors; the first can carry the bank response repr (account data).
            if type(exc) is Exception and str(exc).startswith("Error response:"):
                raise SyncError("DKB returned an error during approval") from None
            if isinstance(exc, ValueError) and "system_id" in str(exc):
                raise SyncError(
                    "DKB login could not be completed (is the FinTS product number registered?)"
                ) from None
            raise

    def _sync_accounts(
        self, session: FintsSession, since_for: Callable[[str], date], sink: SyncSink
    ) -> None:
        today = self._today()
        history = session.max_history_days()
        accounts = session.accounts()
        if not any(a.supports_balance or a.supports_mt940 or a.supports_camt for a in accounts):
            raise SyncError("DKB did not report which operations are supported")
        for acc in accounts:
            kind = kind_from_fints_type(acc.fints_type)
            has_tx = acc.supports_mt940 or acc.supports_camt
            name = acc.name or kind.value.replace("_", " ").title()
            if acc.handle is None:
                sink.note(
                    "no_sepa_data",
                    f"{name}: no SEPA account data from DKB, skipped balance and transactions",
                    name=name,
                )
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
