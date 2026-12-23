"""Interest, dividends and withheld taxes of a year."""

from collections import defaultdict
from collections.abc import Sequence
from typing import Annotated, Any

from fastapi import APIRouter, Query
from sqlalchemy import Row, and_, func, or_, select

from ebbflow import overview
from ebbflow.api.deps import invalid
from ebbflow.api.overview import SessionDep, Today
from ebbflow.api.schemas import CapitalIncomeAccountOut, CapitalIncomeOut, CapitalIncomePayerOut
from ebbflow.models.banking import Account, Category, Transaction

router = APIRouter(prefix="/capital-income")


def _sums(rows: Sequence[Row[Any]]) -> dict[str, Any]:
    """Of income rows."""
    received = sum((r.income for r in rows), overview.ZERO)
    tax = sum((r.tax for r in rows if r.tax is not None), overview.ZERO)
    unknown = sum(r.tax is None for r in rows)
    return {
        "received": received,
        "tax": tax,
        "before_tax": None if unknown else received + tax,
        "unknown_tax": unknown,
    }


def _payers(rows: Sequence[Row[Any]]) -> list[CapitalIncomePayerOut]:
    groups: defaultdict[str, list[Row[Any]]] = defaultdict(list)
    for row in rows:
        groups[(row.counterparty_name or "").casefold()].append(row)
    payers = [
        CapitalIncomePayerOut(name=group[0].counterparty_name, count=len(group), **_sums(group))
        for group in groups.values()
    ]
    return sorted(payers, key=lambda p: (-p.received, (p.name or "").casefold()))


def _split_off(rows: Sequence[Row[Any]]) -> dict[str, Any]:
    """Sums of the income rows, and the tax of all others (known sum, number unknown)."""
    return _sums([r for r in rows if r.income is not None]) | {
        "other_tax": sum(
            (r.tax for r in rows if r.income is None and r.tax is not None), overview.ZERO
        ),
        "unknown_other_tax": sum(r.income is None and r.tax is None for r in rows),
    }


@router.get("")
def get_capital_income(
    session: SessionDep,
    today: Today,
    year: Annotated[int | None, Query(ge=1970)] = None,
) -> CapitalIncomeOut:
    year = today.year if year is None else year
    if year > today.year + 1:
        raise invalid("year", None, "The year lies too far ahead")
    scope = overview.select_accounts(session)
    lines = overview.LINES
    # One row per transaction, so that the tax of a split one counts once.
    income = (
        select(lines.c.transaction_id, func.sum(lines.c.amount).label("amount"))
        .join(Category, Category.id == lines.c.category_id)
        .where(Category.key == "capital_income")
        .group_by(lines.c.transaction_id)
        .subquery()
    )
    rows = session.execute(
        select(
            Transaction.account_id,
            Transaction.booking_date,
            Transaction.counterparty_name,
            Transaction.tax,
            income.c.amount.label("income"),
        )
        .outerjoin(income, income.c.transaction_id == Transaction.id)
        .where(
            Transaction.account_id.in_(scope.account_ids),
            or_(
                income.c.amount.is_not(None),
                Transaction.tax != 0,
                # A sale whose tax could not be read.
                and_(
                    Transaction.tax.is_(None),
                    Transaction.category_hint == "savings",
                    Transaction.amount > 0,
                ),
            ),
        )
        .order_by(Transaction.booking_date.desc(), Transaction.id.desc())  # newest spelling wins
    ).all()
    in_year = [r for r in rows if r.booking_date.year == year]

    accounts = []
    for account in session.scalars(select(Account).order_by(Account.id)):
        own = [r for r in in_year if r.account_id == account.id]
        if own:
            accounts.append(
                CapitalIncomeAccountOut(
                    account_id=account.id,
                    name=account.display_name or account.bank_name,
                    payers=_payers([r for r in own if r.income is not None]),
                    **_split_off(own),
                )
            )
    return CapitalIncomeOut(
        currency=scope.currency,
        other_currencies=scope.other_currencies,
        years=sorted({r.booking_date.year for r in rows} | {today.year}, reverse=True),
        year=year,
        accounts=accounts,
        **_split_off(in_year),
    )
