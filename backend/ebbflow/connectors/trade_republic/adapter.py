"""Thin layer over pytr. Read-only: login, account settings, cash, timeline, portfolio, prices."""

import asyncio
import logging
import re
from collections.abc import Callable, Coroutine, Iterator
from contextlib import AbstractContextManager, contextmanager, suppress
from typing import Any, Protocol

import requests
import websockets
from pytr.api import LOGIN_ERRORS, TradeRepublicApi, TradeRepublicError
from requests.adapters import HTTPAdapter

from ebbflow.connectors.base import SyncError

# pytr logs server messages, cookies' effects and tokens under short names ("api"), and websockets
# logs whole frames and headers at DEBUG. `disabled` also survives pytr resetting the level on
# every new client.
for _name in ("api", "tickers", "portfolio", "utils", "websockets.client"):
    logging.getLogger(_name).disabled = True

APPROVAL_MESSAGE = "Please confirm the login in the Trade Republic app"
CODE_MESSAGE = "Enter the code from your authenticator app"
_HTTP_TIMEOUT = 30.0
_WS_TIMEOUT = 30.0
_PRICE_TIMEOUT = 10.0
_CLOSE_TIMEOUT = 5.0

REJECTED = "Trade Republic rejected the login (check phone number and PIN)"
TOO_MANY = "Too many attempts at Trade Republic; wait a while before trying again"
EXPIRED = "The Trade Republic login request expired; start the sync again"
DECLINED = "The Trade Republic login request was rejected or already used"
BAD_CODE = "Trade Republic did not accept the authenticator code"
REFUSED = "Trade Republic refused this client; Ebbflow may need an update"
UNREACHABLE = "Could not reach Trade Republic"
UNEXPECTED = "Trade Republic answered in an unexpected format"
_CODES = {
    "TOO_MANY_REQUESTS": TOO_MANY,
    "PROCESS_GONE": EXPIRED,
    "NOT_FOUND": EXPIRED,
    "ALREADY_PROCESSED": DECLINED,
    "VALIDATION_CODE_INVALID": BAD_CODE,
    "VALIDATION_CODE_ALREADY_USED": BAD_CODE,
    "MISSING_REQUIRED_HEADER": REFUSED,
}
_REJECTED_CODE = re.compile(r"PIN|CREDENTIAL|PHONE|NUMBER_INVALID|AUTHENTICATION|UNAUTHORI[SZ]ED")


class NoAnswer(SyncError):
    """One request got no usable answer; the session itself may still be fine."""


def _code_text(code: str) -> str | None:
    return _CODES.get(code) or (REJECTED if _REJECTED_CODE.search(code) else None)


def _error_code(body: Any) -> str:
    try:
        return str(body["errors"][0]["errorCode"])
    except (KeyError, IndexError, TypeError):
        return ""


def _status_text(status: int, server: str = "") -> str:
    if status == 429:
        return TOO_MANY
    if status == 426 or (status in (403, 405) and "awselb" in server.lower()):
        return REFUSED
    if status in (401, 403):
        return REJECTED
    return f"Trade Republic returned an error (HTTP {status})"


def _http_text(response: requests.Response | None) -> str:
    if response is None:
        return UNREACHABLE
    try:
        code = _error_code(response.json())
    except ValueError:
        code = ""
    return _code_text(code) or _status_text(
        response.status_code, response.headers.get("server", "")
    )


def _value_text(message: str) -> str:
    """pytr reports login failures as ValueError texts. They are matched, never passed on."""
    for code, text in LOGIN_ERRORS.items():
        if message == text:
            return _CODES[code]
    if "AWS load balancer" in message:
        return REFUSED
    if m := re.fullmatch(r"Login failed with status (\d{3})\.", message):
        return _status_text(int(m[1]))
    if message.startswith("Connection Error"):
        return UNREACHABLE
    if m := re.search(r"Login failed: (\w+)|'errorCode': '(\w+)'", message):
        return _code_text(m[1] or m[2]) or "Trade Republic returned an error"
    return UNEXPECTED


@contextmanager
def _translated() -> Iterator[None]:
    """Every failure becomes a fixed text: no server text, phone number or response body."""
    try:
        yield
    except SyncError:
        raise
    except requests.exceptions.JSONDecodeError:
        raise SyncError(UNEXPECTED) from None
    except requests.HTTPError as exc:
        raise SyncError(_http_text(exc.response)) from None
    except (OSError, websockets.WebSocketException):  # requests' errors are OSErrors too
        raise SyncError(UNREACHABLE) from None
    except TradeRepublicError as exc:
        if "AUTHENTICATION" in _error_code(exc.error):
            raise SyncError("Trade Republic ended the session") from None
        raise NoAnswer("Trade Republic returned an error") from None
    except ValueError as exc:
        raise SyncError(_value_text(str(exc))) from None
    except (KeyError, IndexError, TypeError, AttributeError):
        raise SyncError(UNEXPECTED) from None


class _Timeouts(HTTPAdapter):
    """pytr's requests calls have no timeout."""

    def send(self, request: Any, *args: Any, **kwargs: Any) -> requests.Response:
        kwargs["timeout"] = kwargs.get("timeout") or _HTTP_TIMEOUT
        return super().send(request, *args, **kwargs)


class TradeRepublicSession(Protocol):
    def account_settings(self) -> Any: ...

    def cash(self) -> Any: ...

    def timeline(self, after: str | None) -> Any: ...

    def detail(self, event_id: str) -> Any: ...

    def portfolio(self) -> Any: ...

    def instrument(self, isin: str) -> Any: ...

    def ticker(self, isin: str, exchange: str) -> Any: ...


class _Session:
    """The whole websocket conversation runs in one event loop, owned by this object."""

    def __init__(self, phone: str, pin: str) -> None:
        # Both are non-empty (the connector checks), else pytr would read its credentials file.
        tr = TradeRepublicApi(
            phone_no=phone, pin=pin, save_cookies=False, use_v2_login=True, locale="de"
        )
        # pytr keeps these on the class; syncs run in parallel threads.
        tr.subscriptions = {}
        tr._previous_responses = {}
        tr._lock = asyncio.Lock()
        tr._websession.mount("https://", _Timeouts())
        self._tr = tr
        self._loop = asyncio.new_event_loop()

    def login(self, ask: Callable[[str], str], approve: Callable[..., None]) -> None:
        tr = self._tr
        with _translated():
            tr.initiate_weblogin()
        if tr.weblogin_needs_authenticator:
            code = ask(CODE_MESSAGE).strip()
            if not code:
                raise SyncError(BAD_CODE)
            with _translated():
                tr.complete_weblogin(code)  # posts the code, does not wait for the confirmation

        def poll() -> bool:
            with _translated():
                status = tr._get_weblogin_process().get("status")
            if status in ("CONFIRMED", "COMPLETED"):
                return True
            if status != "PENDING":
                raise SyncError(DECLINED)
            return False

        approve(APPROVAL_MESSAGE, poll)

    def close(self) -> None:
        try:
            with suppress(Exception):  # closing must not replace the sync's own error
                self._loop.run_until_complete(asyncio.wait_for(self._tr.close(), _CLOSE_TIMEOUT))
            self._tr._websession.close()
        finally:
            self._loop.close()

    async def _one(self, subscribe: Coroutine[Any, Any, str]) -> Any:
        subscription_id = await subscribe
        try:
            return await self._tr._recv_subscription(subscription_id)
        finally:
            with suppress(Exception):
                await asyncio.wait_for(self._tr.unsubscribe(subscription_id), _CLOSE_TIMEOUT)

    def _request(self, subscribe: Coroutine[Any, Any, str], timeout: float = _WS_TIMEOUT) -> Any:
        with _translated():
            try:
                return self._loop.run_until_complete(
                    asyncio.wait_for(self._one(subscribe), timeout)
                )
            except TimeoutError:
                raise NoAnswer("Trade Republic did not answer in time") from None

    def account_settings(self) -> Any:
        with _translated():
            return self._tr.settings()

    def cash(self) -> Any:
        return self._request(self._tr.cash())

    def timeline(self, after: str | None) -> Any:
        return self._request(self._tr.timeline_transactions(after))

    def detail(self, event_id: str) -> Any:
        return self._request(self._tr.timeline_detail_v2(event_id))

    def portfolio(self) -> Any:
        return self._request(self._tr.compact_portfolio())

    def instrument(self, isin: str) -> Any:
        return self._request(self._tr.instrument_details(isin), _PRICE_TIMEOUT)

    def ticker(self, isin: str, exchange: str) -> Any:
        return self._request(self._tr.ticker(isin, exchange=exchange), _PRICE_TIMEOUT)


@contextmanager
def _open(
    phone: str, pin: str, ask: Callable[[str], str], approve: Callable[..., None]
) -> Iterator[TradeRepublicSession]:
    session = _Session(phone, pin)
    try:
        session.login(ask, approve)
        yield session
    finally:
        session.close()


def open_session(
    phone: str, pin: str, ask: Callable[[str], str], approve: Callable[..., None]
) -> AbstractContextManager[TradeRepublicSession]:
    """One login attempt, never retried: wrong PINs lock the account."""
    return _open(phone, pin, ask, approve)
