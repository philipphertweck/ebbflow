from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.api.dashboard import put_dashboard
from ebbflow.api.schemas import DashboardBlock, DashboardIn
from ebbflow.models.dashboard import Dashboard


def block(type_: str, width: str) -> dict[str, str]:
    return {"type": type_, "width": width}


def test_default(client: TestClient) -> None:
    body = client.get("/api/dashboard").json()
    assert body["is_default"] is True
    assert [(b["type"], b["width"]) for b in body["blocks"]] == [
        ("month_end", "l"),
        ("per_day", "s"),
        ("net_worth", "s"),
        ("upcoming", "xl"),
        ("categories", "m"),
        ("subscriptions", "s"),
        ("insurances", "s"),
        ("depot", "s"),
        ("goals", "s"),
        ("budgets", "m"),
        ("balance_ahead", "xl"),
        ("balance_history", "full"),
    ]


def test_save_and_read_back_in_order(client: TestClient) -> None:
    for blocks in (
        [block("recent", "m"), block("months", "full"), block("month_end", "l")],
        [block("month_end", "m"), block("recent", "l")],  # replaces the stored row
    ):
        saved = {"blocks": blocks, "is_default": False}
        r = client.put("/api/dashboard", json={"blocks": blocks})
        assert r.status_code == 200
        assert r.json() == saved
        assert client.get("/api/dashboard").json() == saved


def test_new_blocks(client: TestClient) -> None:
    blocks = [block("per_day", "m"), block("balance_ahead", "full"), block("spent", "s")]
    assert client.put("/api/dashboard", json={"blocks": blocks}).status_code == 200
    assert client.get("/api/dashboard").json()["blocks"] == blocks


def test_empty_list_is_not_the_default(client: TestClient) -> None:
    assert client.put("/api/dashboard", json={"blocks": []}).status_code == 200
    assert client.get("/api/dashboard").json() == {"blocks": [], "is_default": False}


@pytest.mark.parametrize(
    "body",
    [
        {"blocks": [block("weather", "s")]},
        {"blocks": [block("month_end", "s")]},
        {"blocks": [block("month_end", "full")]},  # no XL, so no full width either
        {"blocks": [block("spent", "huge")]},
        {"blocks": [block("per_day", "l")]},
        {"blocks": [block("balance_ahead", "m")]},
        {"blocks": [block("spent", "s"), block("spent", "m")]},
        {},
    ],
)
def test_refused(client: TestClient, body: dict[str, Any]) -> None:
    assert client.put("/api/dashboard", json=body).status_code == 422
    assert client.get("/api/dashboard").json()["is_default"] is True


def test_unknown_stored_entries_are_left_out(client: TestClient, db_session: Session) -> None:
    db_session.add(
        Dashboard(
            id=1,
            blocks=[block("weather", "s"), block("spent", "xl"), block("goals", "m")],
        )
    )
    db_session.flush()
    assert client.get("/api/dashboard").json() == {
        "blocks": [block("goals", "m")],
        "is_default": False,
    }


def test_needs_a_login(anonymous_client: TestClient) -> None:
    assert anonymous_client.get("/api/dashboard").status_code == 401
    assert anonymous_client.put("/api/dashboard", json={"blocks": []}).status_code == 401


def test_concurrent_first_saves(committed_db: sessionmaker[Session]) -> None:
    body = DashboardIn(blocks=[DashboardBlock(type="goals", width="s")])

    def save(_: int) -> None:
        with committed_db() as session:
            put_dashboard(body, session)

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(save, range(32)))
