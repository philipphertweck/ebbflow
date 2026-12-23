from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ebbflow import forecast, overview
from ebbflow.api.deps import get_today
from ebbflow.api.schemas import (
    BalancesOut,
    OverviewCategoriesOut,
    OverviewMonthsOut,
)
from ebbflow.db import get_session
from ebbflow.models.banking import Account

router = APIRouter(prefix="/overview")
SessionDep = Annotated[Session, Depends(get_session)]
Today = Annotated[date, Depends(get_today)]
MonthQuery = Annotated[str | None, Query(pattern=r"^[1-9]\d{3}-(0[1-9]|1[0-2])$")]


def get_scope(session: SessionDep, account_id: int | None = None) -> overview.Scope:
    account = None
    if account_id is not None:
        account = session.get(Account, account_id)
        if account is None:
            raise HTTPException(404, "Unknown account")
    return overview.select_accounts(session, account)


ScopeDep = Annotated[overview.Scope, Depends(get_scope)]


@router.get("/months")
def get_months(
    session: SessionDep,
    scope: ScopeDep,
    today: Today,
    months: Annotated[int, Query(ge=1, le=36)] = 12,
) -> OverviewMonthsOut:
    rows = overview.monthly_totals(session, scope.account_ids, today, months)
    return OverviewMonthsOut.model_validate(
        {"currency": scope.currency, "other_currencies": scope.other_currencies, "months": rows},
        from_attributes=True,
    )


@router.get("/categories")
def get_categories(
    session: SessionDep,
    scope: ScopeDep,
    today: Today,
    month: MonthQuery = None,
) -> OverviewCategoriesOut:
    day = today if month is None else date.fromisoformat(f"{month}-01")
    rows = overview.category_totals(session, scope.account_ids, day)
    return OverviewCategoriesOut.model_validate(
        {"currency": scope.currency, "other_currencies": scope.other_currencies, "items": rows},
        from_attributes=True,
    )


@router.get("/balances")
def get_balances(
    session: SessionDep,
    scope: ScopeDep,
    today: Today,
    days: Annotated[int, Query(ge=7, le=1100)] = 365,
    covered: bool = False,  # only the accounts the forecast starts from
) -> BalancesOut:
    ids = forecast.covered_ids(session, scope.account_ids) if covered else scope.account_ids
    points, complete_from = overview.balance_history(session, ids, today, days)
    return BalancesOut.model_validate(
        {
            "currency": scope.currency,
            "other_currencies": scope.other_currencies,
            "points": points,
            "complete_from": complete_from,
        },
        from_attributes=True,
    )
