from datetime import date
from decimal import ROUND_CEILING, Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ebbflow import overview
from ebbflow.api.accounts import latest_balance
from ebbflow.api.deps import invalid
from ebbflow.api.overview import SessionDep, Today
from ebbflow.api.schemas import GoalIn, GoalOut
from ebbflow.models.banking import Account, SavingsGoal

router = APIRouter(prefix="/goals")

State = Literal["reached", "overdue", "open", "unknown"]


def goal_out(session: Session, goal: SavingsGoal, today: date) -> GoalOut:
    account = None if goal.account_id is None else session.get(Account, goal.account_id)
    saved = goal.saved
    if account is not None:
        snap = latest_balance(session, account.id)
        saved = snap.balance if snap else None
    percent: int | None = None
    per_month: Decimal | None = None
    state: State = "unknown"
    if saved is not None:
        percent = max(0, min(100, int(saved * 100 // goal.target)))
        if saved >= goal.target:
            state = "reached"
        elif goal.target_date is not None and goal.target_date < today:
            state = "overdue"
        else:
            state = "open"
            if goal.target_date is not None:
                # Calendar months from the current one through the target's; at least 1 here,
                # because the date has not passed.
                months = (goal.target_date.year - today.year) * 12
                months += goal.target_date.month - today.month + 1
                per_month = ((goal.target - saved) / months).quantize(
                    Decimal("0.01"), rounding=ROUND_CEILING
                )
    return GoalOut(
        id=goal.id,
        name=goal.name,
        target=goal.target,
        target_date=goal.target_date,
        account_id=goal.account_id,
        account_name=None if account is None else account.display_name or account.bank_name,
        currency=goal.currency if account is None else account.currency,
        saved=saved,
        percent=percent,
        per_month=per_month,
        state=state,
    )


def save(session: Session, goal: SavingsGoal, body: GoalIn) -> None:
    if body.account_id is not None:
        account = session.get(Account, body.account_id)
        if account is None:
            raise invalid("account_id", None, "Unknown account")
        goal.currency = account.currency
    goal.name = body.name
    goal.target = body.target
    goal.target_date = body.target_date
    goal.account_id = body.account_id
    goal.saved = body.saved
    session.add(goal)
    try:
        session.commit()
    except IntegrityError:
        # The unique account_id decides, so that concurrent links cannot both succeed.
        session.rollback()
        raise HTTPException(409, "The account already belongs to another goal") from None


@router.get("")
def list_goals(session: SessionDep, today: Today) -> list[GoalOut]:
    goals = session.scalars(select(SavingsGoal).order_by(SavingsGoal.id))
    return [goal_out(session, g, today) for g in goals]


@router.post("", status_code=201)
def create_goal(body: GoalIn, session: SessionDep, today: Today) -> GoalOut:
    goal = SavingsGoal(currency=overview.select_accounts(session).currency)
    save(session, goal, body)
    return goal_out(session, goal, today)


@router.put("/{goal_id}")
def put_goal(goal_id: int, body: GoalIn, session: SessionDep, today: Today) -> GoalOut:
    goal = session.get(SavingsGoal, goal_id)
    if goal is None:
        raise HTTPException(404, "Unknown goal")
    save(session, goal, body)
    return goal_out(session, goal, today)


@router.delete("/{goal_id}", status_code=204)
def delete_goal(goal_id: int, session: SessionDep) -> None:
    goal = session.get(SavingsGoal, goal_id)
    if goal is None:
        raise HTTPException(404, "Unknown goal")
    session.delete(goal)
    session.commit()
