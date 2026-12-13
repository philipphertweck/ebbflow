from fastapi import FastAPI

from ebbflow.api import health
from ebbflow.secrets import install_log_scrubbing


def create_app() -> FastAPI:
    install_log_scrubbing()
    app = FastAPI(title="Ebbflow")
    app.include_router(health.router, prefix="/api")
    return app


app = create_app()
