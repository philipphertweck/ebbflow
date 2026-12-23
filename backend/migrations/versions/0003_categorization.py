"""categorization

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-21 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Literal on purpose: a migration must not change when the app code does.
_BUILT_INS = {
    "expense": (
        "housing",
        "utilities",
        "groceries",
        "dining",
        "household",
        "mobility",
        "travel",
        "shopping",
        "health",
        "insurance",
        "telecom",
        "entertainment",
        "education",
        "children",
        "gifts",
        "fees",
        "taxes",
        "cash",
        "other_expense",
    ),
    "income": ("salary", "benefits", "capital_income", "other_income"),
    "transfer": ("transfer", "card_settlement", "savings"),
}


def upgrade() -> None:
    category = op.create_table(
        "category",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=True),
        sa.Column("name", sa.String(length=100), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_category")),
        sa.UniqueConstraint("key", name=op.f("uq_category_key")),
    )
    op.bulk_insert(
        category,
        [{"key": key, "kind": kind} for kind, keys in _BUILT_INS.items() for key in keys],
    )
    op.create_table(
        "category_rule",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("match", sa.String(length=16), nullable=False),
        sa.Column("pattern", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["category.id"],
            name=op.f("fk_category_rule_category_id_category"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_category_rule")),
        sa.UniqueConstraint("match", "pattern", name=op.f("uq_category_rule_match")),
    )
    op.add_column("transaction", sa.Column("category_id", sa.Integer(), nullable=True))
    op.add_column("transaction", sa.Column("category_source", sa.String(length=8), nullable=True))
    op.create_foreign_key(
        op.f("fk_transaction_category_id_category"),
        "transaction",
        "category",
        ["category_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_transaction_category_id_category"), "transaction", type_="foreignkey"
    )
    op.drop_column("transaction", "category_source")
    op.drop_column("transaction", "category_id")
    op.drop_table("category_rule")
    op.drop_table("category")
