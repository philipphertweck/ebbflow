import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.db import get_engine
from ebbflow.models.banking import Connection
from ebbflow.models.base import Base
from tests.conftest import BACKEND_DIR, check_resettable


def test_migrations_applied(db_session: Session) -> None:
    version = db_session.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    assert version == ScriptDirectory.from_config(cfg).get_current_head()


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


@pytest.mark.parametrize("name", ["ebbflow", "ebbflow_dev", None])
def test_reset_guard_rejects_non_test_databases(name: str | None) -> None:
    with pytest.raises(RuntimeError):
        check_resettable(name)


def test_reset_guard_accepts_test_database() -> None:
    check_resettable("ebbflow_test")


def test_committed_db_truncates_part1(committed_db: sessionmaker[Session]) -> None:
    with committed_db() as session:
        session.add(Connection(connector_id="dkb", label="x", fields={}))
        session.commit()


def test_committed_db_truncates_part2(committed_db: sessionmaker[Session]) -> None:
    with committed_db() as session:
        assert session.query(Connection).count() == 0
