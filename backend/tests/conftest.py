import os
import secrets
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

TEST_DATABASE_URL = os.environ.get(
    "EBBFLOW_TEST_DATABASE_URL",
    "postgresql+psycopg://ebbflow:ebbflow@127.0.0.1:5442/ebbflow_test",
)
# Point the app at the test DB at import time, before any ebbflow module can cache the dev engine.
os.environ["EBBFLOW_DATABASE_URL"] = TEST_DATABASE_URL
os.environ["EBBFLOW_ALLOWED_HOSTS"] = "localhost,127.0.0.1,backend,testserver"

from ebbflow import auth
from ebbflow.config import get_settings
from ebbflow.db import get_engine, get_session, get_sessionmaker, make_engine
from ebbflow.main import create_app
from ebbflow.models.auth import LoginSession
from ebbflow.models.base import Base


def check_resettable(database: str | None) -> None:
    """The schema reset is destructive: only ever run it against a *_test database."""
    if not database or not database.endswith("_test"):
        raise RuntimeError(f"refusing to reset database {database!r}: name must end with '_test'")


BACKEND_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def test_database_url() -> str:
    return TEST_DATABASE_URL


@pytest.fixture(scope="session")
def migrated_engine(test_database_url: str) -> Iterator[Engine]:
    # Belt and braces on top of the import-time env var: drop anything cached earlier.
    os.environ["EBBFLOW_DATABASE_URL"] = test_database_url
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    engine = make_engine(test_database_url)
    check_resettable(engine.url.database)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", test_database_url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    yield engine
    get_engine().dispose()
    engine.dispose()


@pytest.fixture
def db_session(migrated_engine: Engine) -> Iterator[Session]:
    with migrated_engine.connect() as connection:
        outer = connection.begin()
        with Session(connection, join_transaction_mode="create_savepoint") as session:
            yield session
        outer.rollback()


@pytest.fixture
def committed_db(migrated_engine: Engine) -> Iterator[sessionmaker[Session]]:
    """For tests that commit (threads); truncates all model tables afterwards.

    The categories seeded by the migration stay; only what a test added to them is undone.
    """
    yield get_sessionmaker()
    names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables if t.name != "category")
    with migrated_engine.begin() as conn:
        conn.execute(text("SET LOCAL lock_timeout = '5s'"))
        conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
        conn.execute(text("DELETE FROM category WHERE key IS NULL"))
        conn.execute(text("UPDATE category SET name = NULL WHERE name IS NOT NULL"))


@pytest.fixture(autouse=True)
def fast_scrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth, "SCRYPT_N", 2**4)


def log_in(client: TestClient, session: Session) -> None:
    """Give the client a session without going through a password."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    session.add(
        LoginSession(
            token_hash=auth.token_hash(token),
            last_seen_at=now,
            expires_at=now + timedelta(days=30),
        )
    )
    session.commit()
    client.cookies.set(auth.COOKIE, token)


@pytest.fixture
def anonymous_client(db_session: Session, migrated_engine: Engine) -> Iterator[TestClient]:
    def session_override() -> Iterator[Session]:
        yield db_session

    app = create_app()
    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_engine] = lambda: migrated_engine
    with TestClient(app) as c:
        yield c


@pytest.fixture
def client(anonymous_client: TestClient, db_session: Session) -> TestClient:
    log_in(anonymous_client, db_session)
    return anonymous_client


@pytest.fixture
def db_categories(db_session: Session) -> set[str]:
    return set(db_session.scalars(text("SELECT key FROM category WHERE key IS NOT NULL")))
