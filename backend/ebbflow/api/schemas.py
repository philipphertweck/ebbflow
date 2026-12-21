from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from ebbflow.domain import AccountKind, CategoryKind, SyncStatus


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
    category_id: int | None
    category_source: Literal["user", "rule", "default"] | None
    learnable: bool  # whether "always for this counterparty" is possible


class TransactionPage(BaseModel):
    items: list[TransactionOut]
    total: int


CategoryName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]


class CategoryOut(BaseModel):
    id: int
    key: str | None
    name: str | None
    kind: CategoryKind


class CategoryCreate(BaseModel):
    name: CategoryName
    kind: CategoryKind


class CategoryPatch(BaseModel):
    name: CategoryName | None  # null resets a built-in name


class CategoryRuleOut(BaseModel):
    id: int
    match: Literal["counterparty", "text"]
    pattern: str
    category_id: int


class CategoryRuleCreate(BaseModel):
    pattern: str = Field(max_length=255)
    category_id: int


class TransactionCategoryIn(BaseModel):
    category_id: int | None  # null returns the transaction to automatic
    learn: bool = False


class TransactionCategoryOut(BaseModel):
    others_updated: int


class OverviewOut(BaseModel):
    currency: str
    other_currencies: list[str]  # left out: there is no conversion


class MonthOut(BaseModel):
    month: str  # YYYY-MM
    income: Decimal
    expenses: Decimal
    net: Decimal


class OverviewMonthsOut(OverviewOut):
    months: list[MonthOut]


class CategoryTotalOut(BaseModel):
    category_id: int | None  # null = uncategorized
    side: Literal["expense", "income"]
    total: Decimal
    count: int


class OverviewCategoriesOut(OverviewOut):
    items: list[CategoryTotalOut]


class BalancePointOut(BaseModel):
    date: date
    balance: Decimal


class BalancesOut(OverviewOut):
    points: list[BalancePointOut]
    complete_from: date | None


Direction = Literal["in", "out"]
IntervalName = Literal["weekly", "monthly", "quarterly", "half_yearly", "yearly"]


class RecurringItemOut(BaseModel):
    account_id: int
    counterparty_key: str
    name: str
    direction: Direction
    interval: IntervalName
    amount: Decimal  # signed, like monthly_amount
    currency: str
    monthly_amount: Decimal
    next_date: date  # in the past when overdue
    last_date: date
    count: int
    category_id: int | None
    dismissed: bool


class RecurringOut(BaseModel):
    items: list[RecurringItemOut]


class RecurringDismissalIn(BaseModel):
    account_id: int
    counterparty_key: str = Field(min_length=1, max_length=255)
    direction: Direction
    interval: IntervalName
    dismissed: bool


class MonthEndOut(BaseModel):
    month: str  # YYYY-MM
    balance: Decimal


class UpcomingOut(BaseModel):
    date: date
    name: str
    amount: Decimal
    account_id: int


class ForecastOut(OverviewOut):
    start_balance: Decimal
    everyday_per_day: Decimal
    enough_history: bool
    points: list[BalancePointOut]
    month_ends: list[MonthEndOut]
    upcoming: list[UpcomingOut]
