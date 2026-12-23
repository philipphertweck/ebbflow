from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

from ebbflow.csv_import import MAX_BYTES, ColumnMapping, DateFormat, DecimalMark
from ebbflow.domain import AccountKind, CategoryKind, SyncStatus
from ebbflow.statement_import import Format


class FieldOut(BaseModel):
    name: str
    label: str
    type: Literal["text", "password"]
    secret: bool


class ConnectorOut(BaseModel):
    id: str
    name: str
    fields: list[FieldOut]


class SyncNoteOut(BaseModel):
    code: str
    text: str
    params: dict[str, str | int]


class SyncResultOut(BaseModel):
    accounts: int
    new_transactions: int
    corrected_transactions: int
    removed_splits: int
    balance_only: int
    without_balance: int
    notes: list[SyncNoteOut]


class SyncRunOut(BaseModel):
    id: int
    connection_id: int
    status: SyncStatus
    message: str | None
    result: SyncResultOut | None  # null for unfinished, failed and older runs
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


class PositionOut(BaseModel):
    account_id: int
    isin: str
    name: str
    quantity: Decimal
    average_price: Decimal
    price: Decimal | None
    value: Decimal | None
    cost: Decimal
    gain: Decimal | None
    gain_percent: Decimal | None
    as_of: datetime


class DepotOut(BaseModel):
    account_id: int
    name: str
    positions: list[PositionOut]
    value: Decimal | None  # value, gain and gain_percent are null while a price is missing
    cost: Decimal
    gain: Decimal | None
    gain_percent: Decimal | None


class PositionsOut(BaseModel):
    accounts: list[DepotOut]


class SplitOut(BaseModel):
    category_id: int | None  # null = uncategorized
    amount: Decimal


class SplitPartIn(BaseModel):
    category_id: int | None
    amount: Annotated[Decimal, Field(max_digits=14, decimal_places=2)]


class SplitsIn(BaseModel):
    parts: list[SplitPartIn] = Field(max_length=20)  # empty removes the split


Note = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=1000, pattern=r"^[^\x00]*$")
]
Tag = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=50, pattern=r"^[^\x00]*$"),
]


class TransactionPatch(BaseModel):
    note: Note | None = None  # left out: stays; null or empty: none
    tags: Annotated[list[Tag], Field(max_length=20)] | None = None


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
    note: str | None
    tags: list[str]
    splits: list[SplitOut]  # empty = not split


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


# base64 of the largest file; longer content is refused before it is decoded
CsvContent = Annotated[str, StringConstraints(max_length=(MAX_BYTES + 2) // 3 * 4)]


class ImportPreviewIn(BaseModel):
    content: CsvContent
    connection_id: int | None = None
    mapping: ColumnMapping | None = None
    date_format: DateFormat | None = None
    decimal: DecimalMark | None = None


class ImportRowOut(BaseModel):
    booking_date: date
    value_date: date | None
    amount: Decimal
    currency: str
    counterparty_name: str | None
    counterparty_iban: str | None
    purpose: str | None


class ImportErrorOut(BaseModel):
    line: int
    column: str | None
    message: str


class ImportPreviewOut(BaseModel):
    format: Format
    currency: str | None  # as the file states it; null for CSV
    balance: Decimal | None  # closing balance of the file; null for CSV
    balance_date: date | None
    columns: list[str]  # empty unless CSV, as are mapping, date_format and decimal null
    mapping: ColumnMapping | None
    date_format: DateFormat | None
    decimal: DecimalMark | None  # CSV: null is ambiguous, the user has to choose
    decimal_ambiguous: bool
    rows: list[ImportRowOut]
    total: int
    skipped: int
    errors: list[ImportErrorOut]


class ImportAccountIn(BaseModel):
    label: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=255, pattern=r"^[^\x00]*$"
        ),
    ]
    kind: AccountKind
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]


class ImportIn(BaseModel):
    content: CsvContent
    mapping: ColumnMapping | None = None  # required for CSV, as are date_format and decimal
    date_format: DateFormat | None = None
    decimal: DecimalMark | None = None
    connection_id: int | None = None
    account: ImportAccountIn | None = None
    balance: Annotated[Decimal, Field(max_digits=14, decimal_places=2)] | None = None
    balance_date: date | None = None  # today when a balance comes without one

    @model_validator(mode="after")
    def one_target(self) -> "ImportIn":
        if (self.connection_id is None) == (self.account is None):
            raise ValueError("Give either connection_id or account")
        return self


class ImportOut(BaseModel):
    connection_id: int
    account_id: int
    new: int
    duplicates: int
    skipped: int


PositiveAmount = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]


class BudgetIn(BaseModel):
    amount: PositiveAmount


class BudgetOut(BaseModel):
    category_id: int
    amount: Decimal


class BudgetStatusOut(BudgetOut):
    spent: Decimal  # negative when refunds outweigh the expenses
    remaining: Decimal  # negative when over budget


class BudgetsOut(OverviewOut):
    month: str  # YYYY-MM
    items: list[BudgetStatusOut]
    amount: Decimal
    spent: Decimal
    remaining: Decimal


class GoalIn(BaseModel):
    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^\x00]*$"
        ),
    ]
    target: PositiveAmount
    target_date: date | None = None
    account_id: int | None = None
    saved: Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)] | None = None

    @model_validator(mode="after")
    def one_source(self) -> "GoalIn":
        if (self.account_id is None) == (self.saved is None):
            raise ValueError("Give either account_id or saved")
        return self


class GoalOut(BaseModel):
    id: int
    name: str
    target: Decimal
    target_date: date | None
    account_id: int | None
    account_name: str | None
    currency: str
    saved: Decimal | None  # null: no linked balance and nothing entered
    percent: int | None
    per_month: Decimal | None
    state: Literal["reached", "overdue", "open", "unknown"]


class CapitalIncomeSums(BaseModel):
    received: Decimal
    tax: Decimal  # of the transactions where it is known
    before_tax: Decimal | None  # null while a tax is unknown
    unknown_tax: int


class CapitalIncomePayerOut(CapitalIncomeSums):
    name: str | None  # null: the transactions name no counterparty
    count: int


class CapitalIncomeAccountOut(CapitalIncomeSums):
    account_id: int
    name: str
    other_tax: Decimal
    unknown_other_tax: int  # sales whose tax is not known
    payers: list[CapitalIncomePayerOut]


class CapitalIncomeOut(OverviewOut, CapitalIncomeSums):
    years: list[int]
    year: int
    accounts: list[CapitalIncomeAccountOut]
    other_tax: Decimal
    unknown_other_tax: int  # sales whose tax is not known


BlockType = Literal[
    "month_end",
    "net_worth",
    "spent",
    "upcoming",
    "categories",
    "balance_history",
    "months",
    "budgets",
    "goals",
    "subscriptions",
    "insurances",
    "contracts",
    "depot",
    "capital_income",
    "recent",
    "uncategorized",
    "per_day",
    "balance_ahead",
]
BlockWidth = Literal["s", "m", "l", "xl", "full"]

BLOCK_WIDTHS: dict[BlockType, tuple[BlockWidth, ...]] = {
    "month_end": ("m", "l"),
    "net_worth": ("s", "m"),
    "spent": ("s", "m"),
    "upcoming": ("m", "l", "xl", "full"),
    "categories": ("m", "l"),
    "balance_history": ("l", "xl", "full"),
    "months": ("l", "xl", "full"),
    "budgets": ("m", "l"),
    "goals": ("s", "m"),
    "subscriptions": ("s", "m"),
    "insurances": ("s", "m"),
    "contracts": ("s", "m"),
    "depot": ("s", "m"),
    "capital_income": ("s", "m"),
    "recent": ("m", "l"),
    "uncategorized": ("s", "m"),
    "per_day": ("s", "m"),
    "balance_ahead": ("l", "xl", "full"),
}


class DashboardBlock(BaseModel):
    type: BlockType
    width: BlockWidth

    @model_validator(mode="after")
    def width_is_allowed(self) -> "DashboardBlock":
        if self.width not in BLOCK_WIDTHS[self.type]:
            raise ValueError("Width not allowed for this block")
        return self


DEFAULT_DASHBOARD = [
    DashboardBlock(type="month_end", width="l"),
    DashboardBlock(type="per_day", width="s"),
    DashboardBlock(type="net_worth", width="s"),
    DashboardBlock(type="upcoming", width="xl"),
    DashboardBlock(type="categories", width="m"),
    DashboardBlock(type="subscriptions", width="s"),
    DashboardBlock(type="insurances", width="s"),
    DashboardBlock(type="depot", width="s"),
    DashboardBlock(type="goals", width="s"),
    DashboardBlock(type="budgets", width="m"),
    DashboardBlock(type="balance_ahead", width="xl"),
    DashboardBlock(type="balance_history", width="full"),
]


class DashboardIn(BaseModel):
    blocks: list[DashboardBlock]

    @field_validator("blocks")
    @classmethod
    def types_are_unique(cls, blocks: list[DashboardBlock]) -> list[DashboardBlock]:
        if len({b.type for b in blocks}) != len(blocks):
            raise ValueError("Duplicate block")
        return blocks


class DashboardOut(BaseModel):
    blocks: list[DashboardBlock]
    is_default: bool
