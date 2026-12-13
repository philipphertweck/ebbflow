from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ebbflow.api.schemas import TransactionOut, TransactionPage
from ebbflow.db import get_session
from ebbflow.models.banking import Account, Transaction

router = APIRouter()


@router.get("/transactions")
def list_transactions(
    session: Annotated[Session, Depends(get_session)],
    account_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TransactionPage:
    where = [Transaction.account_id == account_id] if account_id is not None else []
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
        )
        for t, a in rows
    ]
    return TransactionPage(items=items, total=total)
