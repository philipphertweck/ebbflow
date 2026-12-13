from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from ebbflow.db import get_engine, make_engine
from ebbflow.main import create_app


@pytest.fixture
def client_with_dead_db() -> Iterator[TestClient]:
    app = create_app()
    dead_engine = make_engine("postgresql+psycopg://x:x@127.0.0.1:1/x")
    app.dependency_overrides[get_engine] = lambda: dead_engine
    with TestClient(app) as c:
        yield c
    dead_engine.dispose()


def test_health_ok(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok"}


def test_health_reports_unreachable_database(client_with_dead_db: TestClient) -> None:
    r = client_with_dead_db.get("/api/health")
    assert r.status_code == 503
    assert r.json() == {"status": "degraded", "database": "unreachable"}


def test_startup_survives_failing_mark_interrupted(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(_: object) -> int:
        raise RuntimeError("db down")

    monkeypatch.setattr("ebbflow.main.mark_interrupted", boom)
    with TestClient(create_app()) as c:
        assert c.app.state.runtime is not None  # type: ignore[attr-defined]
        assert c.get("/api/health").status_code in (200, 503)
