from datetime import date

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from ebbflow import overview
from ebbflow.api.deps import invalid
from ebbflow.api.overview import MonthQuery, SessionDep, Today
from ebbflow.api.schemas import BudgetIn, BudgetOut, BudgetsOut, BudgetStatusOut
from ebbflow.domain import CategoryKind
from ebbflow.models.banking import Budget, Category

router = APIRouter(prefix="/budgets")


@router.get("")
def list_budgets(session: SessionDep, today: Today, month: MonthQuery = None) -> BudgetsOut:
    day = today if month is None else date.fromisoformat(f"{month}-01")
    scope = overview.select_accounts(session)
    spent = {
        t.category_id: t.total
        for t in overview.category_totals(session, scope.account_ids, day)
        if t.side == "expense"
    }
    items = [
        BudgetStatusOut(
            category_id=b.category_id,
            amount=b.amount,
            spent=spent.get(b.category_id, overview.ZERO),
            remaining=b.amount - spent.get(b.category_id, overview.ZERO),
        )
        for b in session.scalars(select(Budget).order_by(Budget.category_id))
    ]
    return BudgetsOut(
        currency=scope.currency,
        other_currencies=scope.other_currencies,
        month=f"{day:%Y-%m}",
        items=items,
        amount=sum((i.amount for i in items), overview.ZERO),
        spent=sum((i.spent for i in items), overview.ZERO),
        remaining=sum((i.remaining for i in items), overview.ZERO),
    )


@router.put("/{category_id}")
def put_budget(category_id: int, body: BudgetIn, session: SessionDep) -> BudgetOut:
    category = session.get(Category, category_id)
    if category is None:
        raise HTTPException(404, "Unknown category")
    if category.kind != CategoryKind.EXPENSE:
        raise invalid("category_id", None, "Only expense categories can have a budget")
    # Upsert: two simultaneous first saves must not collide on the unique category.
    stmt = insert(Budget).values(category_id=category_id, amount=body.amount)
    amount = session.scalars(
        stmt.on_conflict_do_update(
            index_elements=[Budget.category_id], set_={"amount": stmt.excluded.amount}
        ).returning(Budget.amount)
    ).one()
    session.commit()
    return BudgetOut(category_id=category_id, amount=amount)


@router.delete("/{category_id}", status_code=204)
def delete_budget(category_id: int, session: SessionDep) -> None:
    budget = session.scalar(select(Budget).where(Budget.category_id == category_id))
    if budget is None:
        raise HTTPException(404, "No budget for this category")
    session.delete(budget)
    session.commit()
