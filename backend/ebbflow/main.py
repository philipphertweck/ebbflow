from fastapi import FastAPI

from ebbflow.api import health


def create_app() -> FastAPI:
    app = FastAPI(title="Ebbflow")
    app.include_router(health.router, prefix="/api")
    return app


app = create_app()
