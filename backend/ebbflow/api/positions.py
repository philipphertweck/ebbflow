from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ebbflow.api.schemas import DepotOut, PositionOut, PositionsOut
from ebbflow.db import get_session
from ebbflow.models.banking import Account, Position

router = APIRouter()
_CENT = Decimal("0.01")


def _gain(value: Decimal | None, cost: Decimal) -> tuple[Decimal | None, Decimal | None]:
    """(gain, percent of cost)."""
    if value is None:
        return None, None
    gain = value - cost
    percent = (gain * 100 / cost).quantize(_CENT, ROUND_HALF_UP) if cost else None
    return gain, percent


def _position(p: Position) -> PositionOut:
    cost = (p.quantity * p.average_price).quantize(_CENT, ROUND_HALF_UP)
    gain, percent = _gain(p.value, cost)
    return PositionOut(
        account_id=p.account_id,
        isin=p.isin,
        name=p.name,
        quantity=p.quantity,
        average_price=p.average_price,
        price=p.price,
        value=p.value,
        cost=cost,
        gain=gain,
        gain_percent=percent,
        as_of=p.as_of,
    )


@router.get("/positions")
def list_positions(session: Annotated[Session, Depends(get_session)]) -> PositionsOut:
    """Accounts with positions, each sorted by value (positions without a price last)."""
    accounts: dict[int, tuple[Account, list[PositionOut]]] = {}
    for account, position in session.execute(
        select(Account, Position)
        .join(Position, Position.account_id == Account.id)
        .order_by(Account.id, Position.value.desc().nulls_last(), Position.name)
    ):
        accounts.setdefault(account.id, (account, []))[1].append(_position(position))
    result = []
    for account, positions in accounts.values():
        cost = sum((p.cost for p in positions), Decimal("0.00"))
        values = [p.value for p in positions if p.value is not None]
        value = sum(values, Decimal("0.00")) if len(values) == len(positions) else None
        gain, percent = _gain(value, cost)
        result.append(
            DepotOut(
                account_id=account.id,
                name=account.display_name or account.bank_name,
                positions=positions,
                value=value,
                cost=cost,
                gain=gain,
                gain_percent=percent,
            )
        )
    return PositionsOut(accounts=result)
