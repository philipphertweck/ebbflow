from dataclasses import asdict

from fastapi import APIRouter, HTTPException
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert

from ebbflow import forecast, overview, recurring
from ebbflow.api.overview import SessionDep, Today
from ebbflow.api.schemas import (
    ForecastOut,
    RecurringDismissalIn,
    RecurringItemOut,
    RecurringOut,
)
from ebbflow.models.banking import Account, RecurringDismissal

router = APIRouter()


@router.get("/recurring")
def get_recurring(session: SessionDep, today: Today) -> RecurringOut:
    scope = overview.select_accounts(session)
    bookings = recurring.load_bookings(session, scope.account_ids, today)
    series = recurring.mark_dismissed(session, recurring.detect(bookings, today))
    return RecurringOut(
        items=[
            RecurringItemOut.model_validate(
                asdict(s) | {"currency": scope.currency, "monthly_amount": s.monthly_amount}
            )
            for s in series
        ]
    )


@router.put("/recurring/dismissal", status_code=204)
def put_dismissal(body: RecurringDismissalIn, session: SessionDep) -> None:
    if session.get(Account, body.account_id) is None:
        raise HTTPException(404, "Unknown account")
    values = body.model_dump(exclude={"dismissed"})
    if body.dismissed:
        session.execute(insert(RecurringDismissal).values(values).on_conflict_do_nothing())
    else:
        d = RecurringDismissal
        session.execute(delete(d).where(*(getattr(d, k) == v for k, v in values.items())))
    session.commit()


@router.get("/forecast")
def get_forecast(session: SessionDep, today: Today) -> ForecastOut:
    scope = overview.select_accounts(session)
    result = forecast.forecast(session, scope.account_ids, today)
    return ForecastOut.model_validate(
        asdict(result) | {"currency": scope.currency, "other_currencies": scope.other_currencies}
    )
