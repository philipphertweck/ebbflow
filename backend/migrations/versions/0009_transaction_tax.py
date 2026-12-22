"""withheld tax of a transaction

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-22 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("transaction", sa.Column("tax", sa.Numeric(14, 2), nullable=True))
    # A tax payment is the tax as a whole, also the ones synced before; a sync only re-reads
    # the last weeks.
    op.execute("UPDATE transaction SET tax = -amount WHERE category_hint = 'taxes'")


def downgrade() -> None:
    op.drop_column("transaction", "tax")
