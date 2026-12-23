from collections.abc import Callable, Iterator
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from ebbflow.api.deps import get_connectors, get_runtime
from ebbflow.main import create_app
from ebbflow.models.banking import Account, BalanceSnapshot, Connection, Transaction
from ebbflow.sync.runtime import SyncRuntime
from tests.conftest import log_in
from tests.fakes import FakeConnector


@pytest.fixture
def fake_client(client: TestClient) -> TestClient:
    """The rolled-back-session client, with the fake connector registered."""
    fake = FakeConnector()
    client.app.dependency_overrides[get_connectors] = lambda: {"fake": fake}  # type: ignore[attr-defined]
    return client


@pytest.fixture
def make_sync_client(
    committed_db: sessionmaker[Session],
) -> Iterator[Callable[[FakeConnector], tuple[TestClient, SyncRuntime]]]:
    """Client on the real (committing) session plus a SyncRuntime around the given fake."""

    def make(fake: FakeConnector) -> tuple[TestClient, SyncRuntime]:
        runtime = SyncRuntime(
            committed_db, {"fake": fake}, approval_timeout=0.5, poll_interval=0.01
        )
        app = create_app()
        app.dependency_overrides[get_connectors] = lambda: {"fake": fake}
        app.dependency_overrides[get_runtime] = lambda: runtime
        client = TestClient(app)
        with committed_db() as session:
            log_in(client, session)
        return client, runtime

    yield make


@pytest.fixture
def seeded(db_session: Session) -> dict[str, int]:
    conn = Connection(connector_id="fake", label="Main", fields={"login": "user1"})
    db_session.add(conn)
    db_session.flush()
    acc = Account(
        connection_id=conn.id,
        external_id="a1",
        bank_name="Girokonto",
        kind="current",
        currency="EUR",
    )
    db_session.add(acc)
    db_session.flush()
    db_session.add_all(
        [
            BalanceSnapshot(account_id=acc.id, date=date(2026, 12, 1), balance=Decimal("10.00")),
            BalanceSnapshot(account_id=acc.id, date=date(2026, 12, 5), balance=Decimal("1234.50")),
        ]
    )
    for i, (d, amt) in enumerate(
        [(date(2026, 12, 1), "-23.40"), (date(2026, 12, 3), "5.00"), (date(2026, 12, 3), "6.00")]
    ):
        db_session.add(
            Transaction(
                account_id=acc.id,
                external_key=f"k{i}",
                booking_date=d,
                amount=Decimal(amt),
                currency="EUR",
                purpose=f"p{i}",
                raw={},
            )
        )
    db_session.flush()
    return {"connection": conn.id, "account": acc.id}
