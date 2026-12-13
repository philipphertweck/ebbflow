import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from ebbflow.api import accounts, connections, connectors, health, sync_runs, transactions
from ebbflow.config import get_settings
from ebbflow.connectors import available_connectors
from ebbflow.db import get_sessionmaker
from ebbflow.secrets import install_log_scrubbing
from ebbflow.sync.runtime import SyncRuntime, mark_interrupted

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    try:
        mark_interrupted(get_sessionmaker())
    except Exception as exc:  # noqa: BLE001  # DB down: /api/health must still answer 503
        log.warning("could not mark interrupted sync runs: %s", type(exc).__name__)
    app.state.runtime = SyncRuntime(
        get_sessionmaker(),
        available_connectors(settings),
        settings.sync_approval_timeout_seconds,
        settings.sync_poll_interval_seconds,
    )
    yield


async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    # Default 422 echoes `input`, which would reflect a submitted PIN back to the client.
    detail = [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})


def create_app() -> FastAPI:
    install_log_scrubbing()
    app = FastAPI(title="Ebbflow", lifespan=lifespan)
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    for module in (health, connectors, connections, sync_runs, accounts, transactions):
        app.include_router(module.router, prefix="/api")
    return app


app = create_app()
