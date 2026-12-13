from sqlalchemy import text
from sqlalchemy.orm import Session


def test_migrations_applied(db_session: Session) -> None:
    version = db_session.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert version == "0001_baseline"


def test_writes_are_rolled_back_part1(db_session: Session) -> None:
    db_session.execute(text("CREATE TABLE harness_probe (id int)"))
    db_session.execute(text("INSERT INTO harness_probe VALUES (1)"))


def test_writes_are_rolled_back_part2(db_session: Session) -> None:
    exists = db_session.execute(text("SELECT to_regclass('harness_probe')")).scalar_one()
    assert exists is None
