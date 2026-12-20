from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ebbflow.api.deps import get_connectors, get_runtime
from ebbflow.api.schemas import (
    ConnectionCreate,
    ConnectionOut,
    SyncRunOut,
    SyncStart,
    SyncStarted,
)
from ebbflow.connectors.base import Connector
from ebbflow.db import get_session
from ebbflow.models.banking import Connection, SyncRun
from ebbflow.sync.runtime import SyncAlreadyRunning, SyncRuntime

router = APIRouter()


def invalid(where: str, name: str, msg: str) -> HTTPException:
    # Same list shape as FastAPI validation errors (and the OpenAPI schema); names only, never values.
    return HTTPException(422, [{"loc": ["body", where, name], "msg": msg, "type": "value_error"}])


SessionDep = Annotated[Session, Depends(get_session)]


def connection_out(session: Session, c: Connection) -> ConnectionOut:
    # Liveness comes from the DB row, not from the runtime's in-memory state.
    last = session.scalar(
        select(SyncRun).where(SyncRun.connection_id == c.id).order_by(SyncRun.id.desc()).limit(1)
    )
    return ConnectionOut(
        id=c.id,
        connector_id=c.connector_id,
        label=c.label,
        fields=c.fields,
        last_run=SyncRunOut.model_validate(last, from_attributes=True) if last else None,
    )


@router.post("/connections", status_code=201)
def create_connection(
    body: ConnectionCreate,
    session: SessionDep,
    connectors: Annotated[dict[str, Connector], Depends(get_connectors)],
) -> ConnectionOut:
    connector = connectors.get(body.connector_id)
    if connector is None:
        raise invalid("connector_id", body.connector_id, "Unknown connector")
    plain = {f.name for f in connector.credential_fields if not f.secret}
    secret = {f.name for f in connector.credential_fields if f.secret}
    for name in body.fields:
        if name in secret:
            raise invalid("fields", name, "Secret field must not be stored")
        if name not in plain:
            raise invalid("fields", name, "Unexpected field")
    for name in sorted(plain - body.fields.keys()):
        raise invalid("fields", name, "Missing field")
    c = Connection(connector_id=body.connector_id, label=body.label, fields=body.fields)
    session.add(c)
    session.commit()
    return connection_out(session, c)


@router.get("/connections")
def list_connections(session: SessionDep) -> list[ConnectionOut]:
    rows = session.scalars(select(Connection).order_by(Connection.id)).all()
    return [connection_out(session, c) for c in rows]


@router.post("/connections/{connection_id}/sync", status_code=202)
def start_sync(
    connection_id: int,
    body: SyncStart,
    session: SessionDep,
    runtime: Annotated[SyncRuntime, Depends(get_runtime)],
    connectors: Annotated[dict[str, Connector], Depends(get_connectors)],
) -> SyncStarted:
    c = session.get(Connection, connection_id)
    connector = connectors.get(c.connector_id) if c else None
    if connector is None:
        raise HTTPException(404, "Unknown connection")
    expected = {f.name for f in connector.credential_fields if f.secret}
    # Only names go into messages, never values (the PIN must not be echoed).
    for name in sorted(expected - body.secrets.keys()):
        raise invalid("secrets", name, "Missing field")
    for name in sorted(body.secrets.keys() - expected):
        raise invalid("secrets", name, "Unexpected field")
    try:
        return SyncStarted(run_id=runtime.start(connection_id, body.secrets))
    except SyncAlreadyRunning:
        raise HTTPException(409, "A sync is already running") from None
    except LookupError:
        raise HTTPException(404, "Unknown connection") from None


@router.delete("/connections/{connection_id}", status_code=204)
def delete_connection(
    connection_id: int, runtime: Annotated[SyncRuntime, Depends(get_runtime)]
) -> None:
    try:
        runtime.delete(connection_id)
    except SyncAlreadyRunning:
        raise HTTPException(409, "A sync is running for this connection") from None
    except LookupError:
        raise HTTPException(404, "Unknown connection") from None
