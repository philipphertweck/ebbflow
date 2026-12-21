import logging
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from ebbflow import auth, reset_password
from ebbflow.config import Settings, get_settings
from ebbflow.db import get_engine, make_engine
from ebbflow.main import create_app
from ebbflow.models.auth import AppPassword, LoginSession

PASSWORD = "correct horse battery"
OTHER = "another long password"
PUBLIC = {
    ("GET", "/api/health"),
    ("GET", "/api/auth/status"),
    ("POST", "/api/auth/setup"),
    ("POST", "/api/auth/login"),
}


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(anonymous_client: TestClient) -> Clock:
    clock = Clock()
    anonymous_client.app.state.login_limiter.clock = clock  # type: ignore[attr-defined]
    return clock


@pytest.fixture
def anon(anonymous_client: TestClient) -> TestClient:
    return anonymous_client


def setup(c: TestClient, password: str = PASSWORD) -> Any:
    return c.post("/api/auth/setup", json={"password": password})


def login(c: TestClient, password: str = PASSWORD) -> Any:
    return c.post("/api/auth/login", json={"password": password})


def change(c: TestClient, old: str, new: str) -> Any:
    return c.post("/api/auth/password", json={"old_password": old, "new_password": new})


def status(c: TestClient) -> Any:
    return c.get("/api/auth/status").json()


def token_of(c: TestClient) -> str:
    return str(c.cookies[auth.COOKIE])


def use_token(c: TestClient, token: str) -> None:
    c.cookies.clear()
    c.cookies.set(auth.COOKIE, token)


def session_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(LoginSession)) or 0


def age(db: Session, **delta: float) -> None:
    """Pretend every session was last used that long ago."""
    seen = datetime.now(UTC) - timedelta(**delta)
    db.execute(update(LoginSession).values(last_seen_at=seen, expires_at=seen + auth.LIFETIME))
    db.commit()


# access rule


def all_routes(c: TestClient) -> list[tuple[str, str]]:
    return [
        (method, str(route.path))
        for route in iter_route_contexts(c.app.routes)  # type: ignore[attr-defined]
        for method in route.methods or ()
    ]


@pytest.mark.parametrize("content", ["{}", "{not json", "[1]", ""])
def test_every_route_needs_a_session_except_the_allow_list(anon: TestClient, content: str) -> None:
    routes = all_routes(anon)
    assert len(routes) > 25
    assert PUBLIC <= set(routes)
    for method, path in routes:
        if (method, path) in PUBLIC:
            continue
        url = path.replace("{", "").replace("}", "")
        for cookie in (None, "made-up-token"):
            anon.cookies.clear()
            if cookie:
                anon.cookies.set(auth.COOKIE, cookie)
            r = anon.request(
                method, url, content=content, headers={"Content-Type": "application/json"}
            )
            assert r.status_code == 401, (method, path, r.status_code, r.text)


def test_a_new_route_is_protected_without_being_listed(anon: TestClient) -> None:
    anon.app.add_api_route("/api/brand-new", lambda: "secret")  # type: ignore[attr-defined]
    assert anon.get("/api/brand-new").status_code == 401


def test_malformed_json_with_a_session_stays_422(client: TestClient) -> None:
    r = client.post(
        "/api/categories", content="{nope", headers={"Content-Type": "application/json"}
    )
    assert r.status_code == 422


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_api_docs_are_off(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 404


# status, setup, login, logout


def test_status_in_all_three_states(anon: TestClient) -> None:
    assert status(anon) == {"password_set": False, "logged_in": False}
    assert setup(anon).status_code == 204
    assert status(anon) == {"password_set": True, "logged_in": True}
    anon.cookies.clear()
    assert status(anon) == {"password_set": True, "logged_in": False}


def test_setup_only_once(anon: TestClient) -> None:
    assert setup(anon).status_code == 204
    anon.cookies.clear()
    assert setup(anon, OTHER).status_code == 409
    assert auth.COOKIE not in anon.cookies
    assert login(anon).status_code == 204


def test_setup_is_atomic_when_another_one_wins(
    anon: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = auth.new_password

    def racing(password: str) -> dict[str, Any]:
        db_session.add(AppPassword(id=1, **real(OTHER)))
        db_session.commit()
        return real(password)

    monkeypatch.setattr(auth, "new_password", racing)
    assert setup(anon).status_code == 409
    assert session_count(db_session) == 0
    assert login(anon, OTHER).status_code == 204


@pytest.mark.parametrize("password", ["x" * 9, "secret-9x", "y" * 201])
def test_password_length_and_no_echo(
    anon: TestClient, password: str, caplog: pytest.LogCaptureFixture
) -> None:
    r = setup(anon, password)
    assert r.status_code == 422
    assert password not in r.text
    assert password not in caplog.text


@pytest.mark.parametrize("password", [" " * 10, "p" * 200, "ü€🔑" * 4])
def test_any_password_of_valid_length_is_taken_as_is(anon: TestClient, password: str) -> None:
    assert setup(anon, password).status_code == 204
    assert login(anon, password).status_code == 204
    assert login(anon, password[:-1]).status_code == 401


def test_password_is_scrubbed_from_logs(
    anon: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    real = auth.new_password

    def leaky(password: str) -> dict[str, Any]:
        logging.getLogger("leak").warning("got %s", password)
        return real(password)

    monkeypatch.setattr(auth, "new_password", leaky)
    setup(anon)
    assert "got ***" in caplog.text
    assert PASSWORD not in caplog.text


def test_stored_values_and_real_scrypt_parameters(
    anon: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(auth, "SCRYPT_N", 2**15)
    assert setup(anon).status_code == 204
    row = db_session.get_one(AppPassword, 1)
    assert (row.n, row.r, row.p, len(row.hash)) == (2**15, 8, 3, 32)
    assert PASSWORD.encode() not in row.hash + row.salt
    stored = db_session.scalars(select(LoginSession.token_hash)).all()
    assert stored == [auth.token_hash(token_of(anon))]
    assert token_of(anon) not in stored
    # the stored parameters are used, not the current ones
    monkeypatch.setattr(auth, "SCRYPT_N", 2**4)
    assert login(anon).status_code == 204
    assert login(anon, OTHER).status_code == 401


def test_login_without_password_set(anon: TestClient) -> None:
    assert login(anon).status_code == 409


def test_login_wrong_password(anon: TestClient, db_session: Session) -> None:
    setup(anon)
    anon.cookies.clear()
    r = login(anon, OTHER)
    assert r.status_code == 401
    assert "set-cookie" not in r.headers
    assert session_count(db_session) == 1


def test_login_replaces_the_old_session_and_drops_expired_ones(
    anon: TestClient, db_session: Session
) -> None:
    setup(anon)
    age(db_session, days=31)
    anon.cookies.clear()
    assert login(anon).status_code == 204
    assert session_count(db_session) == 1
    first = token_of(anon)
    assert login(anon).status_code == 204
    assert token_of(anon) != first
    assert session_count(db_session) == 1
    use_token(anon, first)
    assert anon.get("/api/categories").status_code == 401


def test_logout_revokes(anon: TestClient, db_session: Session) -> None:
    setup(anon)
    token = token_of(anon)
    r = anon.post("/api/auth/logout", json={})
    assert r.status_code == 204
    assert f'{auth.COOKIE}=""' in r.headers["set-cookie"]
    assert session_count(db_session) == 0
    use_token(anon, token)
    assert anon.get("/api/categories").status_code == 401


# cookie and expiry


@pytest.mark.parametrize("secure", [False, True])
def test_cookie_attributes(anon: TestClient, secure: bool) -> None:
    anon.app.dependency_overrides[get_settings] = lambda: Settings(cookie_secure=secure)  # type: ignore[attr-defined]
    cookie = setup(anon).headers["set-cookie"].lower()
    for attribute in ("httponly", "samesite=strict", "path=/", "max-age=2592000"):
        assert attribute in cookie
    assert ("; secure" in cookie) is secure


def test_cookie_secure_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Settings().cookie_secure is False
    monkeypatch.setenv("EBBFLOW_COOKIE_SECURE", "true")
    assert Settings().cookie_secure is True


def test_session_expires_30_days_after_last_use(anon: TestClient, db_session: Session) -> None:
    setup(anon)
    age(db_session, days=30, seconds=1)
    assert anon.get("/api/categories").status_code == 401
    assert status(anon)["logged_in"] is False


def test_sliding_expiry_writes_at_most_hourly(anon: TestClient, db_session: Session) -> None:
    setup(anon)
    age(db_session, minutes=59)
    before = db_session.scalars(select(LoginSession.last_seen_at)).one()
    r = anon.get("/api/categories")
    assert r.status_code == 200
    assert "set-cookie" not in r.headers
    assert db_session.scalars(select(LoginSession.last_seen_at)).one() == before

    age(db_session, days=29)
    r = anon.get("/api/categories")
    assert "max-age=2592000" in r.headers["set-cookie"].lower()
    assert token_of(anon) in r.headers["set-cookie"]
    expires = db_session.scalars(select(LoginSession.expires_at)).one()
    assert expires > datetime.now(UTC) + timedelta(days=29, hours=23)


def test_status_and_204_endpoints_refresh_the_cookie_too(
    anon: TestClient, db_session: Session, seeded: dict[str, int]
) -> None:
    setup(anon)
    age(db_session, hours=2)
    assert "set-cookie" in anon.get("/api/auth/status").headers
    age(db_session, hours=2)
    body = {
        "account_id": seeded["account"],
        "counterparty_key": "x",
        "direction": "out",
        "interval": "monthly",
    }
    r = anon.put("/api/recurring/dismissal", json={**body, "dismissed": False})
    assert r.status_code == 204
    assert "set-cookie" in r.headers
    age(db_session, hours=2)
    r = anon.post("/api/auth/logout", json={})
    assert r.headers.get_list("set-cookie")[-1].startswith(f'{auth.COOKIE}=""')


# password change


def test_password_change(anon: TestClient, db_session: Session) -> None:
    setup(anon)
    elsewhere = token_of(anon)
    anon.cookies.clear()
    login(anon)
    assert session_count(db_session) == 2

    assert change(anon, OTHER, OTHER).status_code == 401
    r = change(anon, PASSWORD, "too-short")
    assert r.status_code == 422
    assert PASSWORD not in r.text
    assert "too-short" not in r.text
    assert session_count(db_session) == 2

    assert change(anon, PASSWORD, OTHER).status_code == 204
    assert session_count(db_session) == 1
    assert anon.get("/api/categories").status_code == 200
    use_token(anon, elsewhere)
    assert anon.get("/api/categories").status_code == 401
    anon.cookies.clear()
    assert login(anon).status_code == 401
    assert login(anon, OTHER).status_code == 204


# guessing


def fail(c: TestClient, times: int) -> None:
    for _ in range(times):
        assert login(c, OTHER).status_code == 401


def refused(c: TestClient, seconds: int) -> None:
    r = login(c)  # the right password is refused too
    assert r.status_code == 429
    assert r.headers["retry-after"] == str(seconds)


def test_lockout_doubles_up_to_15_minutes(anon: TestClient, clock: Clock) -> None:
    setup(anon)
    fail(anon, 5)
    refused(anon, 30)
    clock.now += 29.5
    refused(anon, 1)
    clock.now += 0.5
    for seconds in (60, 120, 240, 480, 900, 900):
        fail(anon, 1)
        refused(anon, seconds)
        clock.now += seconds


def test_right_password_resets_the_counter(anon: TestClient, clock: Clock) -> None:
    setup(anon)
    fail(anon, 4)
    assert login(anon).status_code == 204
    fail(anon, 5)
    refused(anon, 30)
    clock.now += 30
    assert login(anon).status_code == 204
    fail(anon, 5)
    refused(anon, 30)


def test_wrong_old_password_counts_as_a_guess(anon: TestClient, clock: Clock) -> None:
    setup(anon)
    for _ in range(5):
        assert change(anon, OTHER, OTHER).status_code == 401
    assert change(anon, PASSWORD, OTHER).status_code == 429
    refused(anon, 30)


@pytest.fixture
def committing_app(committed_db: sessionmaker[Session]) -> Iterator[Any]:
    yield create_app()


def test_parallel_guesses_cannot_bypass_the_limit(committing_app: Any) -> None:
    assert setup(TestClient(committing_app)).status_code == 204
    with ThreadPoolExecutor(12) as pool:
        codes = list(
            pool.map(lambda _: login(TestClient(committing_app), OTHER).status_code, range(12))
        )
    assert sorted(codes) == [401] * 5 + [429] * 7


def test_parallel_setup_sets_one_password(committing_app: Any) -> None:
    with ThreadPoolExecutor(4) as pool:
        codes = list(pool.map(lambda _: setup(TestClient(committing_app)).status_code, range(4)))
    assert sorted(codes) == [204, 409, 409, 409]


# database down, reset command


def test_status_with_dead_database_is_a_server_error(monkeypatch: pytest.MonkeyPatch) -> None:
    dead = make_engine("postgresql+psycopg://x:x@127.0.0.1:1/x")
    monkeypatch.setattr("ebbflow.db.get_engine", lambda: dead)
    app = create_app()
    app.dependency_overrides[get_engine] = lambda: dead
    c = TestClient(app, raise_server_exceptions=False)
    assert c.get("/api/auth/status").status_code == 500
    assert c.get("/api/health").status_code == 503
    dead.dispose()


def test_reset_password(committing_app: Any, capsys: pytest.CaptureFixture[str]) -> None:
    c = TestClient(committing_app)
    setup(c)
    reset_password.main()
    assert "removed" in capsys.readouterr().out
    assert status(c) == {"password_set": False, "logged_in": False}
    assert c.get("/api/categories").status_code == 401
    assert setup(c, OTHER).status_code == 204
