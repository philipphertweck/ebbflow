import base64
import json
from dataclasses import asdict
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ebbflow import csv_import
from ebbflow.api.deps import get_today, invalid
from ebbflow.api.schemas import ImportIn, ImportOut, ImportPreviewIn, ImportPreviewOut
from ebbflow.categorize import lock, recategorize
from ebbflow.db import get_session
from ebbflow.domain import AccountInfo
from ebbflow.keys import assign_keys
from ebbflow.models.banking import Account, Connection
from ebbflow.storage import store_balance, store_transactions, upsert_account

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]
TodayDep = Annotated[date, Depends(get_today)]

CSV = "csv"  # connector_id and external_id of an imported account; not a connector


def _read(content: str) -> csv_import.Table:
    try:
        data = base64.b64decode(content, validate=True)
    except ValueError:
        raise invalid("content", None, "Not valid base64") from None
    try:
        return csv_import.read(data)
    except csv_import.CsvError as exc:
        raise invalid("content", None, str(exc)) from None


def _existing(session: Session, connection_id: int, for_update: bool) -> tuple[Connection, Account]:
    query = select(Connection).where(Connection.id == connection_id, Connection.connector_id == CSV)
    connection = session.scalar(query.with_for_update() if for_update else query)
    if connection is None:
        raise HTTPException(404, "Unknown CSV account")
    account = session.scalars(select(Account).where(Account.connection_id == connection_id)).one()
    return connection, account


def _remembered(connection: Connection, columns: list[str]) -> csv_import.ColumnMapping | None:
    stored = connection.fields.get("mapping")
    if stored is None:
        return None
    mapping = csv_import.ColumnMapping(**json.loads(stored))
    return mapping if set(mapping.columns()) <= set(columns) else None


@router.post("/imports/preview")
def preview_import(body: ImportPreviewIn, session: SessionDep, today: TodayDep) -> ImportPreviewOut:
    table = _read(body.content)
    connection = account = None
    if body.connection_id is not None:
        connection, account = _existing(session, body.connection_id, for_update=False)
    mapping = body.mapping
    if mapping is None and connection is not None:
        mapping = _remembered(connection, table.columns)
    mapping = mapping or csv_import.guess_mapping(table.columns)
    try:
        parsed = csv_import.parse(
            table,
            mapping,
            today,
            account.currency if account else None,
            body.date_format,
            body.decimal,
        )
    except csv_import.CsvError as exc:
        raise invalid("mapping", None, str(exc)) from None
    return ImportPreviewOut.model_validate(
        {
            "columns": table.columns,
            "mapping": mapping,
            "date_format": parsed.date_format,
            "decimal": parsed.decimal,
            "decimal_ambiguous": parsed.decimal_ambiguous,
            "rows": parsed.rows[:10],
            "total": parsed.total,
            "skipped": parsed.skipped,
            "errors": parsed.errors[:20],
        },
        from_attributes=True,
    )


@router.post("/imports")
def import_csv(body: ImportIn, session: SessionDep, today: TodayDep) -> ImportOut:
    table = _read(body.content)
    if not body.mapping.complete():
        raise invalid("mapping", None, "Choose the date and the amount columns")
    balance_date = body.balance_date or today
    # one day of slack: the browser's time zone may be ahead of the server's
    if not date(1970, 1, 1) <= balance_date <= today + timedelta(days=1):
        raise invalid("balance_date", None, "Date out of range")

    # Everything below is one transaction. The advisory lock comes first (see categorize.lock); the
    # row lock makes a deletion or a second import of this connection wait, or us wait for it.
    lock(session)
    connection = account = None
    if body.connection_id is not None:
        connection, account = _existing(session, body.connection_id, for_update=True)
    currency = account.currency if account else body.account.currency  # type: ignore[union-attr]
    try:
        parsed = csv_import.parse(
            table, body.mapping, today, currency, body.date_format, body.decimal
        )
    except csv_import.CsvError as exc:
        raise invalid("mapping", None, str(exc)) from None
    if parsed.errors:
        raise HTTPException(
            422,
            [
                {
                    "loc": ["body", "content"],
                    "msg": e.message,
                    "type": "value_error",
                    "line": e.line,
                    "column": e.column,
                }
                for e in parsed.errors[:20]
            ],
        )

    if connection is None:
        assert body.account is not None
        connection = Connection(connector_id=CSV, label=body.account.label)
        session.add(connection)
        session.flush()
    if account is None:
        assert body.account is not None
        info = AccountInfo(
            external_id=CSV,
            bank_name=body.account.label,
            kind=body.account.kind,
            currency=currency,
            supports_balance=True,
            supports_transactions=True,
        )
        account = upsert_account(session, connection.id, info)
    # JSON in one string: connection.fields is a str -> str map in the API
    connection.fields = {"mapping": json.dumps(asdict(body.mapping))}
    new = store_transactions(session, account.id, assign_keys(parsed.rows))
    if body.balance is not None:
        store_balance(session, account.id, balance_date, body.balance)
    recategorize(session)
    result = ImportOut(
        connection_id=connection.id,
        account_id=account.id,
        new=new,
        duplicates=len(parsed.rows) - new,
        skipped=parsed.skipped,
    )
    session.commit()
    return result
