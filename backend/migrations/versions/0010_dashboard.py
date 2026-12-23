"""dashboard layout

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-23 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "dashboard",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("blocks", postgresql.JSONB(), nullable=False),
        sa.CheckConstraint("id = 1", name=op.f("ck_dashboard_single_row")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dashboard")),
    )


def downgrade() -> None:
    op.drop_table("dashboard")
