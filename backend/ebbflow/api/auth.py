from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ebbflow import auth
from ebbflow.config import Settings, get_settings
from ebbflow.db import get_session
from ebbflow.models.auth import AppPassword, LoginSession
from ebbflow.secrets import scrubber

router = APIRouter()

SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

# Everything else needs a session.
PUBLIC = frozenset(
    {
        ("GET", "/api/health"),
        ("GET", "/api/auth/status"),
        ("POST", "/api/auth/setup"),
        ("POST", "/api/auth/login"),
    }
)


class AuthStatus(BaseModel):
    password_set: bool
    logged_in: bool


class NewPassword(BaseModel):
    password: str = Field(min_length=10, max_length=200)


class Login(BaseModel):
    password: str = Field(max_length=200)


class PasswordChange(BaseModel):
    old_password: str = Field(max_length=200)
    new_password: str = Field(min_length=10, max_length=200)


def _cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        auth.COOKIE,
        token,
        max_age=int(auth.LIFETIME.total_seconds()),
        httponly=True,
        samesite="strict",
        secure=settings.cookie_secure,
    )


def _use_session(
    request: Request, response: Response, session: Session, settings: Settings
) -> int | None:
    token = request.cookies.get(auth.COOKIE)
    found = auth.use_session(session, token)
    if found is None:
        return None
    session_id, extended = found
    if extended and token:
        _cookie(response, token, settings)  # the browser's copy has to slide along
    return session_id


def require_session(
    request: Request, response: Response, session: SessionDep, settings: SettingsDep
) -> None:
    """The access rule, installed once for the whole app."""
    if (request.method, request.url.path) in PUBLIC:
        return
    session_id = _use_session(request, response, session, settings)
    if session_id is None:
        raise HTTPException(401, "Not logged in")
    request.state.login_session_id = session_id


def is_refused(request: Request) -> bool:
    """For errors FastAPI raises before any dependency runs (unparsable JSON)."""
    if (request.method, request.url.path) in PUBLIC:
        return False
    provider = request.app.dependency_overrides.get(get_session, get_session)
    with contextmanager(provider)() as session:
        return auth.find_session(session, request.cookies.get(auth.COOKIE)) is None


@contextmanager
def _guess(request: Request, *passwords: str) -> Iterator[auth.LoginLimiter]:
    """One password operation at a time (bounds scrypt memory too), kept out of the logs."""
    limiter: auth.LoginLimiter = request.app.state.login_limiter
    for value in passwords:
        scrubber.register(value)
    try:
        with limiter.lock:
            yield limiter
    except auth.Locked as exc:
        raise HTTPException(
            429, "Too many wrong passwords", {"Retry-After": str(exc.retry_after)}
        ) from None
    finally:
        for value in passwords:
            scrubber.unregister(value)


def _verify(limiter: auth.LoginLimiter, password: str, row: AppPassword) -> None:
    limiter.check()
    ok = auth.verify_password(password, row)
    limiter.record(ok)
    if not ok:
        raise HTTPException(401, "Wrong password")


def _log_in(request: Request, response: Response, session: Session, settings: Settings) -> None:
    token = auth.create_session(session, request.cookies.get(auth.COOKIE))
    session.commit()
    _cookie(response, token, settings)


@router.get("/auth/status")
def auth_status(
    request: Request, response: Response, session: SessionDep, settings: SettingsDep
) -> AuthStatus:
    return AuthStatus(
        logged_in=_use_session(request, response, session, settings) is not None,
        password_set=session.get(AppPassword, 1) is not None,
    )


@router.post("/auth/setup", status_code=204)
def setup(
    body: NewPassword,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
) -> None:
    already = HTTPException(409, "A password is already set")
    with _guess(request, body.password):
        if session.get(AppPassword, 1) is not None:  # spares the hashing
            raise already
        statement = insert(AppPassword).values(id=1, **auth.new_password(body.password))
        inserted = session.scalar(statement.on_conflict_do_nothing().returning(AppPassword.id))
        if inserted is None:
            raise already
        _log_in(request, response, session, settings)


@router.post("/auth/login", status_code=204)
def login(
    body: Login, request: Request, response: Response, session: SessionDep, settings: SettingsDep
) -> None:
    with _guess(request, body.password) as limiter:
        row = session.get(AppPassword, 1)
        if row is None:
            raise HTTPException(409, "No password is set yet")
        _verify(limiter, body.password, row)
        _log_in(request, response, session, settings)


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, session: SessionDep) -> None:
    session.execute(delete(LoginSession).where(LoginSession.id == request.state.login_session_id))
    session.commit()
    response.delete_cookie(auth.COOKIE, httponly=True, samesite="strict")


@router.post("/auth/password", status_code=204)
def change_password(body: PasswordChange, request: Request, session: SessionDep) -> None:
    with _guess(request, body.old_password, body.new_password) as limiter:
        row = session.get(AppPassword, 1)
        if row is None:  # reset while this request was on its way
            raise HTTPException(401, "Not logged in")
        _verify(limiter, body.old_password, row)
        for name, value in auth.new_password(body.new_password).items():
            setattr(row, name, value)
        session.execute(
            delete(LoginSession).where(LoginSession.id != request.state.login_session_id)
        )
        session.commit()
