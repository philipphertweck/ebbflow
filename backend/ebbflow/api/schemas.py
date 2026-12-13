from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from ebbflow.domain import AccountKind, SyncStatus


class FieldOut(BaseModel):
    name: str
    label: str
    type: Literal["text", "password"]
    secret: bool


class ConnectorOut(BaseModel):
    id: str
    name: str
    fields: list[FieldOut]


class SyncRunOut(BaseModel):
    id: int
    connection_id: int
    status: SyncStatus
    message: str | None
    error: str | None
    started_at: datetime
    finished_at: datetime | None


class ConnectionCreate(BaseModel):
    connector_id: str
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
    fields: dict[str, str]


class ConnectionOut(BaseModel):
    id: int
    connector_id: str
    label: str
    fields: dict[str, str]
    last_run: SyncRunOut | None


class SyncStart(BaseModel):
    secrets: dict[str, str]


class SyncStarted(BaseModel):
    run_id: int


class AnswerIn(BaseModel):
    text: str = Field(max_length=256)


class AccountOut(BaseModel):
    id: int
    connection_id: int
    name: str
    bank_name: str
    display_name: str | None
    kind: AccountKind
    kind_set_by_user: bool
    currency: str
    balance_available: bool
    transactions_available: bool
    balance: Decimal | None
    balance_date: date | None


class AccountPatch(BaseModel):
    display_name: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None
    ) = None
    kind: AccountKind | None = None


class TransactionOut(BaseModel):
    id: int
    account_id: int
    account_name: str
    booking_date: date
    value_date: date | None
    amount: Decimal
    currency: str
    counterparty_name: str | None
    counterparty_iban: str | None
    purpose: str | None


class TransactionPage(BaseModel):
    items: list[TransactionOut]
    total: int
