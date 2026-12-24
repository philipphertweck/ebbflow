from decimal import Decimal

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError

from ebbflow.db import get_engine
from ebbflow.models.base import Base
from tests.conftest import BACKEND_DIR

EXPENSE = (
    "housing utilities groceries dining household mobility travel shopping health insurance "
    "telecom entertainment education children gifts fees taxes cash other_expense"
)
SEEDED = {
    "expense": EXPENSE.split(),
    "income": ["salary", "benefits", "capital_income", "other_income"],
    "transfer": ["transfer", "card_settlement", "savings"],
}


def seeded(engine: Engine) -> set[tuple[str, str]]:
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT key, kind FROM category WHERE name IS NULL"))
        return {(k, kind) for k, kind in rows}


def test_models_match_migrations(migrated_engine: Engine) -> None:
    with migrated_engine.connect() as conn:
        assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []


def test_categorization_migration_downgrades_and_seeds(
    migrated_engine: Engine, test_database_url: str
) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", test_database_url.replace("%", "%%"))
    try:
        command.downgrade(cfg, "0002")
        assert not inspect(migrated_engine).has_table("category")
        assert not inspect(migrated_engine).has_table("recurring_dismissal")
        columns = {c["name"] for c in inspect(migrated_engine).get_columns("transaction")}
        assert not columns & {"category_id", "category_source"}
    finally:
        command.upgrade(cfg, "head")
        get_engine().dispose()
    assert seeded(migrated_engine) == {(k, kind) for kind, keys in SEEDED.items() for k in keys}


def test_login_migration_downgrades(migrated_engine: Engine, test_database_url: str) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", test_database_url.replace("%", "%%"))
    try:
        command.downgrade(cfg, "0004")
        assert not inspect(migrated_engine).has_table("app_password")
        assert not inspect(migrated_engine).has_table("login_session")
    finally:
        command.upgrade(cfg, "head")
        get_engine().dispose()
    assert inspect(migrated_engine).has_table("app_password")
    with pytest.raises(IntegrityError), migrated_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO app_password (id, salt, hash, n, r, p) VALUES (2, '', '', 1, 1, 1)")
        )


def test_trade_republic_migration_downgrades(
    migrated_engine: Engine, test_database_url: str
) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", test_database_url.replace("%", "%%"))
    try:
        command.downgrade(cfg, "0005")
        assert not inspect(migrated_engine).has_table("position")
        assert "iban" not in {c["name"] for c in inspect(migrated_engine).get_columns("account")}
    finally:
        command.upgrade(cfg, "head")
        get_engine().dispose()
    assert inspect(migrated_engine).has_table("position")


def test_budgets_goals_migration_downgrades(
    migrated_engine: Engine, test_database_url: str
) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", test_database_url.replace("%", "%%"))
    try:
        command.downgrade(cfg, "0006")
        assert not inspect(migrated_engine).has_table("budget")
        assert not inspect(migrated_engine).has_table("savings_goal")
    finally:
        command.upgrade(cfg, "head")
        get_engine().dispose()
    assert inspect(migrated_engine).has_table("budget")
    assert inspect(migrated_engine).has_table("savings_goal")


def test_splits_migration_keeps_existing_rows(
    migrated_engine: Engine, test_database_url: str
) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", test_database_url.replace("%", "%%"))
    try:
        command.downgrade(cfg, "0007")
        assert not inspect(migrated_engine).has_table("transaction_split")
        columns = {c["name"] for c in inspect(migrated_engine).get_columns("transaction")}
        assert not columns & {"note", "tags"}
        with migrated_engine.begin() as conn:
            conn.execute(
                text(
                    "WITH c AS (INSERT INTO connection (connector_id, label) VALUES ('m', 'm') "
                    "RETURNING id), a AS (INSERT INTO account (connection_id, external_id, "
                    "bank_name, kind, currency) SELECT id, 'm', 'm', 'current', 'EUR' FROM c "
                    "RETURNING id) INSERT INTO transaction (account_id, external_key, "
                    "booking_date, amount, currency, raw) "
                    "SELECT id, 'm', '2026-12-01', -1, 'EUR', '{}' FROM a"
                )
            )
        command.upgrade(cfg, "head")
        with migrated_engine.connect() as conn:
            assert conn.execute(text("SELECT note, tags FROM transaction")).all() == [(None, [])]
    finally:
        command.upgrade(cfg, "head")
        with migrated_engine.begin() as conn:
            conn.execute(text("DELETE FROM connection WHERE connector_id = 'm'"))
        get_engine().dispose()


def test_tax_migration_fills_tax_payments_and_downgrades(
    migrated_engine: Engine, test_database_url: str
) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", test_database_url.replace("%", "%%"))
    try:
        command.downgrade(cfg, "0008")
        assert "tax" not in {c["name"] for c in inspect(migrated_engine).get_columns("transaction")}
        with migrated_engine.begin() as conn:
            conn.execute(
                text(
                    "WITH c AS (INSERT INTO connection (connector_id, label) VALUES ('m', 'm') "
                    "RETURNING id), a AS (INSERT INTO account (connection_id, external_id, "
                    "bank_name, kind, currency) SELECT id, 'm', 'm', 'current', 'EUR' FROM c "
                    "RETURNING id) INSERT INTO transaction (account_id, external_key, "
                    "booking_date, amount, currency, raw, category_hint) "
                    "SELECT a.id, v.k, '2026-12-01', v.amount, 'EUR', '{}', v.hint FROM a, "
                    "(VALUES ('1', -0.19, 'taxes'), ('2', 5, NULL)) AS v(k, amount, hint)"
                )
            )
        command.upgrade(cfg, "head")
        with migrated_engine.connect() as conn:
            rows = conn.execute(text("SELECT tax FROM transaction ORDER BY external_key")).all()
            assert rows == [(Decimal("0.19"),), (None,)]
    finally:
        command.upgrade(cfg, "head")
        with migrated_engine.begin() as conn:
            conn.execute(text("DELETE FROM connection WHERE connector_id = 'm'"))
        get_engine().dispose()


def test_dashboard_migration_downgrades(migrated_engine: Engine, test_database_url: str) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", test_database_url.replace("%", "%%"))
    try:
        command.downgrade(cfg, "0009")
        assert not inspect(migrated_engine).has_table("dashboard")
    finally:
        command.upgrade(cfg, "head")
        get_engine().dispose()
    with pytest.raises(IntegrityError), migrated_engine.begin() as conn:
        conn.execute(text("INSERT INTO dashboard (id, blocks) VALUES (2, '[]')"))


def test_sync_result_migration_downgrades(migrated_engine: Engine, test_database_url: str) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", test_database_url.replace("%", "%%"))

    def columns() -> set[str]:
        return {c["name"] for c in inspect(migrated_engine).get_columns("sync_run")}

    try:
        command.downgrade(cfg, "0010")
        assert "result" not in columns()
    finally:
        command.upgrade(cfg, "head")
        get_engine().dispose()
    assert "result" in columns()
