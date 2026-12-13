from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.db import get_engine
from ebbflow.models.base import Base


def test_migrations_applied(db_session: Session) -> None:
    version = db_session.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert version == "0001_baseline"


def test_writes_are_rolled_back_part1(db_session: Session) -> None:
    db_session.execute(text("CREATE TABLE harness_probe (id int)"))
    db_session.execute(text("INSERT INTO harness_probe VALUES (1)"))


def test_writes_are_rolled_back_part2(db_session: Session) -> None:
    exists = db_session.execute(text("SELECT to_regclass('harness_probe')")).scalar_one()
    assert exists is None


def test_app_engine_points_at_test_database(migrated_engine: Engine) -> None:
    assert get_engine().url.database == "ebbflow_test"


def test_naming_convention() -> None:
    assert Base.metadata.naming_convention["uq"] == "uq_%(table_name)s_%(column_0_name)s"


def test_committed_db_is_bound_to_test_database(committed_db: sessionmaker[Session]) -> None:
    assert committed_db.kw["bind"].url.database == "ebbflow_test"
