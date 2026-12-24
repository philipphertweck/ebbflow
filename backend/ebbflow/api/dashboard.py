from fastapi import APIRouter
from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import insert

from ebbflow.api.overview import SessionDep
from ebbflow.api.schemas import DEFAULT_DASHBOARD, DashboardBlock, DashboardIn, DashboardOut
from ebbflow.models.dashboard import Dashboard

router = APIRouter(prefix="/dashboard")


@router.get("")
def get_dashboard(session: SessionDep) -> DashboardOut:
    row = session.get(Dashboard, 1)
    if row is None:
        return DashboardOut(blocks=DEFAULT_DASHBOARD, is_default=True)
    blocks = []
    for entry in row.blocks:
        try:
            blocks.append(DashboardBlock.model_validate(entry))
        except ValidationError:
            pass  # a type or width this version does not know, e.g. after a downgrade
    return DashboardOut(blocks=blocks, is_default=False)


@router.put("")
def put_dashboard(body: DashboardIn, session: SessionDep) -> DashboardOut:
    blocks = [b.model_dump() for b in body.blocks]
    # One statement, so that concurrent first saves cannot collide.
    session.execute(
        insert(Dashboard)
        .values(id=1, blocks=blocks)
        .on_conflict_do_update(index_elements=["id"], set_={"blocks": blocks})
    )
    session.commit()
    return DashboardOut(blocks=body.blocks, is_default=False)
