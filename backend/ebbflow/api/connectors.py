from typing import Annotated

from fastapi import APIRouter, Depends

from ebbflow.api.deps import get_connectors
from ebbflow.api.schemas import ConnectorOut, FieldOut
from ebbflow.connectors.base import Connector

router = APIRouter()


def connector_out(c: Connector) -> ConnectorOut:
    return ConnectorOut(
        id=c.id,
        name=c.name,
        fields=[
            FieldOut(name=f.name, label=f.label, type=f.type, secret=f.secret)
            for f in c.credential_fields
        ],
    )


@router.get("/connectors")
def list_connectors(
    connectors: Annotated[dict[str, Connector], Depends(get_connectors)],
) -> list[ConnectorOut]:
    return [connector_out(c) for c in connectors.values()]
