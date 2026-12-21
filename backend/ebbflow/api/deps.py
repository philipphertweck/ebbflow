from datetime import date
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from ebbflow.config import Settings, get_settings
from ebbflow.connectors import available_connectors
from ebbflow.connectors.base import Connector
from ebbflow.sync.runtime import SyncRuntime


def get_runtime(request: Request) -> SyncRuntime:
    runtime: SyncRuntime = request.app.state.runtime
    return runtime


def get_connectors(
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Connector]:
    return available_connectors(settings)


def get_today() -> date:
    return date.today()


def invalid(where: str, name: str | None, msg: str) -> HTTPException:
    # Same list shape as FastAPI validation errors (and the OpenAPI schema); names only, never values.
    loc = ["body", where] if name is None else ["body", where, name]
    return HTTPException(422, [{"loc": loc, "msg": msg, "type": "value_error"}])
