"""One household password, server-side sessions, and a brake on guessing."""

import hashlib
import hmac
import math
import secrets
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from ebbflow.models.auth import AppPassword, LoginSession

COOKIE = "ebbflow_session"
LIFETIME = timedelta(days=30)
TOUCH_AFTER = timedelta(hours=1)
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 3


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(
        password.encode(),
        salt=salt,
        n=n,
        r=r,
        p=p,
        maxmem=256 * r * (n + p + 2),  # the default of 32 MiB is just too small
        dklen=32,
    )


def new_password(password: str) -> dict[str, Any]:
    """Column values for an AppPassword row."""
    salt = secrets.token_bytes(16)
    n, r, p = SCRYPT_N, SCRYPT_R, SCRYPT_P
    return {"salt": salt, "hash": _scrypt(password, salt, n, r, p), "n": n, "r": r, "p": p}


def verify_password(password: str, row: AppPassword) -> bool:
    return hmac.compare_digest(_scrypt(password, row.salt, row.n, row.r, row.p), row.hash)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(session: Session, old_token: str | None) -> str:
    """Add a session and return its token. Drops expired ones and the one being replaced."""
    now = datetime.now(UTC)
    stale = LoginSession.expires_at <= now
    if old_token:
        stale = or_(stale, LoginSession.token_hash == token_hash(old_token))
    session.execute(delete(LoginSession).where(stale))
    token = secrets.token_urlsafe(32)
    session.add(
        LoginSession(token_hash=token_hash(token), last_seen_at=now, expires_at=now + LIFETIME)
    )
    return token


def find_session(session: Session, token: str | None) -> LoginSession | None:
    if not token:
        return None
    return session.scalar(
        select(LoginSession).where(
            LoginSession.token_hash == token_hash(token),
            LoginSession.expires_at > datetime.now(UTC),
        )
    )


def use_session(session: Session, token: str | None) -> tuple[int, bool] | None:
    """(id, extended) of a valid session, else None. Ends the transaction either way."""
    row = find_session(session, token)
    result = None
    if row is not None:
        now = datetime.now(UTC)
        extend = now - row.last_seen_at >= TOUCH_AFTER
        result = (row.id, extend)
        if extend:  # a Core update: no error if a parallel logout just deleted the row
            session.execute(
                update(LoginSession)
                .where(LoginSession.id == row.id)
                .values(last_seen_at=now, expires_at=now + LIFETIME)
            )
    session.commit()
    return result


class Locked(Exception):
    def __init__(self, retry_after: int) -> None:
        self.retry_after = retry_after


class LoginLimiter:
    """Guesses for the whole installation, in memory: one worker, one user.

    Hold `lock` from `check` to `record`, so parallel guesses cannot slip past the limit.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self.lock = threading.Lock()
        self._failures = 0
        self._locked_until = 0.0

    def check(self) -> None:
        wait = self._locked_until - self.clock()
        if wait > 0:
            raise Locked(math.ceil(wait))

    def record(self, ok: bool) -> None:
        if ok:
            self._failures, self._locked_until = 0, 0.0
            return
        self._failures += 1
        if self._failures >= 5:
            self._locked_until = self.clock() + min(30 * 2 ** min(self._failures - 5, 5), 900)
