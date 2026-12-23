"""The real adapter and pytr, with requests and the websocket faked at the edge."""

import asyncio
import json
import logging
from collections.abc import Callable
from typing import Any

import pytest
import requests
from requests.adapters import HTTPAdapter

from ebbflow.connectors.base import SyncError
from ebbflow.connectors.trade_republic import adapter

PHONE = "+491700000000"
MARKER = "server-marker-8731"


class Http:
    """Answers every HTTPS request of pytr; records what was sent."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.timeouts: list[Any] = []
        self.login: tuple[int, Any, dict[str, str]] = (200, {"processId": "p1"}, {})
        self.statuses = ["PENDING", "CONFIRMED"]
        self.required_action: str | None = None

    def send(self, _self: Any, request: requests.PreparedRequest, **kwargs: Any) -> Any:
        url = str(request.url)
        assert url.startswith("https://api.traderepublic.com/")
        path = url.split(".com", 1)[1]
        self.calls.append((str(request.method), path))
        self.timeouts.append(kwargs.get("timeout"))
        headers: dict[str, str] = {}
        if path == "/api/v2/auth/web/login":
            status, body, headers = self.login
        elif path.endswith("/authenticator-verification"):
            status, body = 200, {}
        elif "/processes/" in path:
            quiet = sum("/processes/" in p for _, p in self.calls) == 1
            status, body = 200, {"requiredAction": self.required_action}
            if not quiet:
                body = {"status": self.statuses.pop(0)}
        elif path == "/api/v2/auth/account":
            status, body = 200, {"securitiesAccountNumber": "1", "cashAccount": {}}
        else:
            status, body = 200, {}
        response = requests.Response()
        response.status_code = status
        response._content = json.dumps(body).encode()
        response.headers.update(headers)
        response.url = url
        return response


class Socket:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.queue: list[str] = []
        self.close_code: int | None = None
        self.answers: dict[str, str] = {
            "cash": 'A [{"currencyId": "EUR", "amount": 1}]',
            "instrument": "E " + json.dumps({"errors": [{"errorCode": MARKER}]}),
        }

    async def send(self, message: str) -> None:
        self.sent.append(message)
        if message.startswith("connect "):
            self.queue.append("connected")
        elif message.startswith("sub "):
            _, sid, payload = message.split(" ", 2)
            if (answer := self.answers.get(json.loads(payload)["type"])) is not None:
                self.queue.append(f"{sid} {answer}")

    async def recv(self) -> str:
        if not self.queue:
            await asyncio.sleep(3600)
        return self.queue.pop(0)

    async def close(self) -> None:
        self.close_code = 1000


@pytest.fixture
def http(monkeypatch: pytest.MonkeyPatch) -> Http:
    fake = Http()
    monkeypatch.setattr(HTTPAdapter, "send", lambda *a, **k: fake.send(*a, **k))
    return fake


@pytest.fixture
def socket(monkeypatch: pytest.MonkeyPatch) -> Socket:
    fake = Socket()

    async def connect(url: str, **kwargs: Any) -> Socket:
        assert url == "wss://api.traderepublic.com"
        return fake

    monkeypatch.setattr("websockets.connect", connect)
    return fake


class Approve:
    def __init__(self) -> None:
        self.messages: list[str] = []
        self.polls: list[bool] = []

    def __call__(self, message: str, poll: Callable[[], bool]) -> None:
        self.messages.append(message)
        while not (done := poll()):
            self.polls.append(done)
        self.polls.append(done)


def no_code(message: str) -> str:
    raise AssertionError(message)


def test_login_and_requests(http: Http, socket: Socket) -> None:
    approve = Approve()
    with adapter.open_session(PHONE, "1234", no_code, approve) as session:
        assert session.account_settings()["securitiesAccountNumber"] == "1"
        assert session.cash() == [{"currencyId": "EUR", "amount": 1}]
        tr = session._tr  # type: ignore[attr-defined]
        assert tr.subscriptions == {} and tr.subscriptions is not type(tr).subscriptions
        assert tr._previous_responses is not type(tr)._previous_responses
    assert approve.messages == [adapter.APPROVAL_MESSAGE] and approve.polls == [False, True]
    assert [p for _, p in http.calls].count("/api/v2/auth/web/login") == 1
    assert all(t == 30.0 for t in http.timeouts)
    assert any(m.startswith("unsub ") for m in socket.sent)
    assert socket.close_code == 1000


def test_authenticator_code_is_posted_then_confirmed(http: Http, socket: Socket) -> None:
    http.required_action = "AUTHENTICATOR_VERIFICATION"
    asked: list[str] = []

    def ask(message: str) -> str:
        asked.append(message)
        return " 123456 "

    approve = Approve()
    with adapter.open_session(PHONE, "1234", ask, approve):
        pass
    assert asked == [adapter.CODE_MESSAGE] and approve.polls == [False, True]
    assert any(p.endswith("/authenticator-verification") for _, p in http.calls)


def test_errors_and_server_messages_stay_out_of_logs(
    http: Http,
    socket: Socket,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(adapter, "_PRICE_TIMEOUT", 0.05)
    with adapter.open_session(PHONE, "1234", no_code, Approve()) as session:
        with pytest.raises(adapter.NoAnswer) as error:
            session.instrument("XF0000000001")
        assert MARKER not in str(error.value)
        monkeypatch.setitem(socket.answers, "timelineDetailV2", "E {}")
        with pytest.raises(adapter.NoAnswer):
            session.detail("x")
        with pytest.raises(adapter.NoAnswer):
            session._request(session._tr.ticker("XF0000000001"), 0.05)  # type: ignore[attr-defined]
    out = capsys.readouterr()
    assert MARKER not in caplog.text + out.out + out.err
    for name in ("api", "websockets.client"):
        assert logging.getLogger(name).disabled


@pytest.mark.parametrize(
    "status, body, headers, text",
    [
        (401, {}, {}, adapter.REJECTED),
        (403, {}, {}, adapter.REJECTED),
        (400, {"errors": [{"errorCode": "PIN_INVALID"}]}, {}, adapter.REJECTED),
        (400, {"errors": [{"errorCode": "MISSING_REQUIRED_HEADER"}]}, {}, adapter.REFUSED),
        (405, {}, {"server": "awselb/2.0"}, adapter.REFUSED),
        (426, {}, {}, adapter.REFUSED),
        (429, {}, {}, adapter.TOO_MANY),
        (400, {"errors": [{"errorCode": "TOO_MANY_REQUESTS"}]}, {}, adapter.TOO_MANY),
        (500, MARKER, {}, "Trade Republic returned an error (HTTP 500)"),
        (200, {"errors": [{"errorCode": "PIN_INVALID"}]}, {}, adapter.REJECTED),
        (200, {}, {}, adapter.UNEXPECTED),
    ],
)
def test_login_errors(
    http: Http, socket: Socket, status: int, body: Any, headers: dict[str, str], text: str
) -> None:
    http.login = (status, body, headers)
    with (
        pytest.raises(SyncError) as error,
        adapter.open_session(PHONE, "1234", no_code, Approve()),
    ):
        pass
    assert str(error.value) == text
    assert len(http.calls) == 1 and socket.sent == []  # one attempt, no retry


@pytest.mark.parametrize("status", ["REJECTED", "EXPIRED"])
def test_unconfirmed_login(http: Http, socket: Socket, status: str) -> None:
    http.statuses = [status]
    with (
        pytest.raises(SyncError, match="rejected or already used"),
        adapter.open_session(PHONE, "1234", no_code, Approve()),
    ):
        pass


def test_no_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: Any, **kwargs: Any) -> Any:
        raise requests.ConnectionError(PHONE)

    monkeypatch.setattr(HTTPAdapter, "send", fail)
    with (
        pytest.raises(SyncError) as error,
        adapter.open_session(PHONE, "1234", no_code, Approve()),
    ):
        pass
    assert str(error.value) == adapter.UNREACHABLE


@pytest.mark.parametrize(
    "message, text",
    [
        ("The login request expired. Please start again.", adapter.EXPIRED),
        ("That authenticator code is not correct.", adapter.BAD_CODE),
        ("Login failed with status 429.", adapter.TOO_MANY),
        ("Connection Error: failed 31", adapter.UNREACHABLE),
    ],
)
def test_pytr_value_errors(message: str, text: str) -> None:
    with pytest.raises(SyncError) as error, adapter._translated():
        raise ValueError(message)
    assert str(error.value) == text
