from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.config import get_settings


def make_engine(url: str) -> Engine:
    return create_engine(
        url,
        connect_args={"connect_timeout": 2},
        pool_pre_ping=True,
        hide_parameters=True,  # keep bound values (IBANs, purposes) out of exception text
    )


@lru_cache
def get_engine() -> Engine:
    return make_engine(get_settings().database_url)


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(get_engine())


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
