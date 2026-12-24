from typing import Any

from sqlalchemy import CheckConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ebbflow.models.base import Base


class Dashboard(Base):
    """The one dashboard layout of the household: at most one row."""

    __tablename__ = "dashboard"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    blocks: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
