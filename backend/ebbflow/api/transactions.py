from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import StringConstraints
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ebbflow.api.deps import invalid
from ebbflow.api.schemas import (
    TransactionCategoryIn,
    TransactionCategoryOut,
    TransactionOut,
    TransactionPage,
)
from ebbflow.categorize import counterparty_key, learnable, lock, recategorize, upsert_rule
from ebbflow.db import get_session
from ebbflow.models.banking import Account, Category, Transaction

router = APIRouter()


@router.get("/transactions")
def list_transactions(
    session: Annotated[Session, Depends(get_session)],
    account_id: int | None = None,
    category_id: int | None = None,
    uncategorized: bool = False,
    date_from: date | None = None,
    date_to: date | None = None,
    q: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TransactionPage:
    where = []
    if account_id is not None:
        where.append(Transaction.account_id == account_id)
    if category_id is not None:
        where.append(Transaction.category_id == category_id)
    if uncategorized:
        where.append(Transaction.category_id.is_(None))
    if date_from is not None:
        where.append(Transaction.booking_date >= date_from)
    if date_to is not None:
        where.append(Transaction.booking_date <= date_to)
    if q:
        where.append(
            or_(
                Transaction.counterparty_name.icontains(q, autoescape=True),
                Transaction.purpose.icontains(q, autoescape=True),
            )
        )
    total = session.scalar(select(func.count()).select_from(Transaction).where(*where)) or 0
    rows = session.execute(
        select(Transaction, Account)
        .join(Account, Account.id == Transaction.account_id)
        .where(*where)
        .order_by(Transaction.booking_date.desc(), Transaction.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    items = [
        TransactionOut(
            id=t.id,
            account_id=t.account_id,
            account_name=a.display_name or a.bank_name,
            booking_date=t.booking_date,
            value_date=t.value_date,
            amount=t.amount,
            currency=t.currency,
            counterparty_name=t.counterparty_name,
            counterparty_iban=t.counterparty_iban,
            purpose=t.purpose,
            category_id=t.category_id,
            category_source=t.category_source,
            learnable=learnable(t.counterparty_name),
        )
        for t, a in rows
    ]
    return TransactionPage(items=items, total=total)


@router.put("/transactions/{transaction_id}/category")
def set_category(
    transaction_id: int,
    body: TransactionCategoryIn,
    session: Annotated[Session, Depends(get_session)],
) -> TransactionCategoryOut:
    lock(session)
    t = session.get(Transaction, transaction_id)
    if t is None:
        raise HTTPException(404, "Unknown transaction")
    if body.category_id is not None and session.get(Category, body.category_id) is None:
        raise invalid("category_id", None, "Unknown category")
    rule_key = None
    if body.learn:
        if body.category_id is None or not learnable(t.counterparty_name):
            raise invalid("learn", None, "No rule can be learned from this")
        rule_key = counterparty_key(t.counterparty_name)
    t.category_id = body.category_id
    t.category_source = None if body.category_id is None else "user"
    session.flush()
    if rule_key is not None and body.category_id is not None:
        upsert_rule(session, "counterparty", rule_key, body.category_id)
    changed = recategorize(session)
    session.refresh(t)
    # A row returned to automatic is part of the count if it got a category again.
    own = body.category_id is None and t.category_source is not None
    session.commit()
    return TransactionCategoryOut(others_updated=changed - own)
