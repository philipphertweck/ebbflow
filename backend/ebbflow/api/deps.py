from typing import Annotated

from fastapi import Depends, Request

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
