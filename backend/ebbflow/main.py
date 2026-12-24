import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ebbflow.api import (
    accounts,
    auth,
    budgets,
    capital_income,
    categories,
    connections,
    connectors,
    dashboard,
    forecast,
    goals,
    health,
    imports,
    overview,
    positions,
    sync_runs,
    transactions,
)
from ebbflow.auth import LoginLimiter
from ebbflow.categorize import recategorize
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
    try:
        with get_sessionmaker()() as session:
            recategorize(session)  # new default rules reach old rows
            session.commit()
    except Exception as exc:  # noqa: BLE001
        log.warning("could not recategorize transactions: %s", type(exc).__name__)
    app.state.runtime = SyncRuntime(
        get_sessionmaker(),
        available_connectors(settings),
        settings.sync_approval_timeout_seconds,
        settings.sync_poll_interval_seconds,
    )
    yield


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Unparsable JSON is rejected before dependencies run: apply the access rule here as well.
    unparsable = any(e["type"] == "json_invalid" for e in exc.errors())
    if unparsable and await run_in_threadpool(auth.is_refused, request):
        return JSONResponse(status_code=401, content={"detail": "Not logged in"})
    # Default 422 echoes `input`, which would reflect a submitted PIN back to the client.
    detail = [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})


def create_app() -> FastAPI:
    install_log_scrubbing()
    app = FastAPI(
        title="Ebbflow",
        lifespan=lifespan,
        dependencies=[Depends(auth.require_session)],  # default-deny for every route
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.login_limiter = LoginLimiter()
    hosts = get_settings().allowed_hosts

    @app.middleware("http")
    async def reject_cross_origin(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # CSRF: refuse state-changing requests from other sites (including login CSRF).
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            origin = request.headers.get("origin")
            fetch_site = request.headers.get("sec-fetch-site")
            if (
                (fetch_site is not None and fetch_site not in ("same-origin", "none"))
                or origin == "null"
                or (origin is not None and urlsplit(origin).hostname not in hosts)
            ):
                return JSONResponse(
                    status_code=403, content={"detail": "Cross-origin request rejected"}
                )
            # A cross-origin JSON request needs a CORS preflight, and we configure no CORS.
            # Every mutating endpoint takes a JSON body, so no exemption for empty bodies.
            media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
            if media_type != "application/json":
                return JSONResponse(
                    status_code=415, content={"detail": "Content-Type must be application/json"}
                )
        return await call_next(request)

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    for module in (
        health,
        auth,
        connectors,
        connections,
        sync_runs,
        accounts,
        transactions,
        categories,
        overview,
        forecast,
        imports,
        positions,
        budgets,
        goals,
        capital_income,
        dashboard,
    ):
        app.include_router(module.router, prefix="/api")
    return app


app = create_app()
