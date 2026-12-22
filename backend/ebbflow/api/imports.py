import base64
import json
from dataclasses import asdict, replace
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ebbflow import csv_import, statement_import
from ebbflow.api.deps import get_today, invalid
from ebbflow.api.schemas import ImportIn, ImportOut, ImportPreviewIn, ImportPreviewOut
from ebbflow.categorize import lock, recategorize
from ebbflow.db import get_session
from ebbflow.domain import AccountInfo, TransactionRow
from ebbflow.keys import assign_keys
from ebbflow.models.banking import Account, Connection
from ebbflow.statement_import import NAMES, Format, Statement, StatementError
from ebbflow.storage import store_balance, store_transactions, upsert_account

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]
TodayDep = Annotated[date, Depends(get_today)]

CSV: Format = "csv"  # also connector_id and external_id of every imported account; not a connector


def _decode(content: str) -> bytes:
    try:
        return base64.b64decode(content, validate=True)
    except ValueError:
        raise invalid("content", None, "Not valid base64") from None


def _read(data: bytes) -> csv_import.Table:
    try:
        return csv_import.read(data)
    except csv_import.CsvError as exc:
        raise invalid("content", None, str(exc)) from None


def _statement(data: bytes, fmt: Format, today: date) -> Statement:
    try:
        return statement_import.read(data, fmt, today)
    except StatementError as exc:
        raise invalid("content", None, str(exc)) from None


def _existing(session: Session, connection_id: int, for_update: bool) -> tuple[Connection, Account]:
    query = select(Connection).where(Connection.id == connection_id, Connection.connector_id == CSV)
    connection = session.scalar(query.with_for_update() if for_update else query)
    if connection is None:
        raise HTTPException(404, "Unknown CSV account")
    account = session.scalars(select(Account).where(Account.connection_id == connection_id)).one()
    return connection, account


def _check_format(connection: Connection, fmt: Format) -> None:
    # formats word the same transaction differently, which would double it
    known: Format = connection.fields.get("format", CSV)
    if fmt != known:
        raise HTTPException(
            409,
            f"This account imports {NAMES[known]} files, this file is {NAMES[fmt]}",
        )


def _check_account(statement: Statement, account: Account) -> None:
    if statement.iban and account.iban and statement.iban != account.iban:
        raise HTTPException(409, "The file belongs to another IBAN than the account")
    _check_currency(statement, account.currency)


def _check_currency(statement: Statement, currency: str) -> None:
    if statement.currency and statement.currency != currency:
        raise invalid("content", None, "The file is in another currency than the account")


def _remembered(connection: Connection, columns: list[str]) -> csv_import.ColumnMapping | None:
    stored = connection.fields.get("mapping")
    if stored is None:
        return None
    mapping = csv_import.ColumnMapping(**json.loads(stored))
    return mapping if set(mapping.columns()) <= set(columns) else None


@router.post("/imports/preview")
def preview_import(body: ImportPreviewIn, session: SessionDep, today: TodayDep) -> ImportPreviewOut:
    data = _decode(body.content)
    fmt = statement_import.detect(data)
    connection = account = None
    if body.connection_id is not None:
        connection, account = _existing(session, body.connection_id, for_update=False)
        _check_format(connection, fmt)
    if fmt != CSV:
        statement = _statement(data, fmt, today)
        if account:
            _check_account(statement, account)
        return ImportPreviewOut.model_validate(
            {
                "format": fmt,
                "currency": statement.currency,
                "balance": statement.balance,
                "balance_date": statement.balance_date,
                "columns": [],
                "mapping": None,
                "date_format": None,
                "decimal": None,
                "decimal_ambiguous": False,
                "rows": [
                    # where the file names none, as for CSV
                    replace(r, currency=r.currency or (account.currency if account else "EUR"))
                    for r in statement.rows[:10]
                ],
                "total": len(statement.rows),
                "skipped": statement.skipped,
                "errors": [],
            },
            from_attributes=True,
        )
    table = _read(data)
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
            "format": fmt,
            "currency": None,
            "balance": None,
            "balance_date": None,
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


def _parse_csv(
    body: ImportIn, table: csv_import.Table, today: date, currency: str
) -> tuple[list[TransactionRow], int]:
    assert body.mapping is not None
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
    return parsed.rows, parsed.skipped


@router.post("/imports")
def import_file(body: ImportIn, session: SessionDep, today: TodayDep) -> ImportOut:
    data = _decode(body.content)
    fmt = statement_import.detect(data)
    table = statement = None
    if fmt == CSV:
        table = _read(data)
        for name in ("mapping", "date_format", "decimal"):
            if getattr(body, name) is None:
                raise invalid(name, None, "Field required")
        assert body.mapping is not None
        if not body.mapping.complete():
            raise invalid("mapping", None, "Choose the date and the amount columns")
    else:
        statement = _statement(data, fmt, today)
    balance_date = body.balance_date or today
    # one day of slack: the browser's time zone may be ahead of the server's
    if not date(1970, 1, 1) <= balance_date <= today + timedelta(days=1):
        raise invalid("balance_date", None, "Date out of range")
    balance = body.balance
    if balance is None and statement and statement.balance is not None:
        balance = statement.balance
        assert statement.balance_date is not None
        balance_date = statement.balance_date

    # Everything below is one transaction. The advisory lock comes first (see categorize.lock); the
    # row lock makes a deletion or a second import of this connection wait, or us wait for it.
    lock(session)
    connection = account = None
    if body.connection_id is not None:
        connection, account = _existing(session, body.connection_id, for_update=True)
        _check_format(connection, fmt)
    currency = account.currency if account else body.account.currency  # type: ignore[union-attr]
    if statement:
        if account:
            _check_account(statement, account)
        else:
            _check_currency(statement, currency)
        rows = [replace(r, currency=currency) for r in statement.rows]
        skipped = statement.skipped
    else:
        assert table is not None
        rows, skipped = _parse_csv(body, table, today, currency)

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
    if statement:
        connection.fields = {"format": fmt}
        if statement.iban:  # lets transfers between own accounts be recognized
            account.iban = statement.iban
    else:
        assert body.mapping is not None
        # JSON in one string: connection.fields is a str -> str map in the API
        connection.fields = {"mapping": json.dumps(asdict(body.mapping))}
    new = store_transactions(session, account.id, assign_keys(rows))
    if balance is not None:
        store_balance(session, account.id, balance_date, balance)
    recategorize(session)
    result = ImportOut(
        connection_id=connection.id,
        account_id=account.id,
        new=new,
        duplicates=len(rows) - new,
        skipped=skipped,
    )
    session.commit()
    return result
