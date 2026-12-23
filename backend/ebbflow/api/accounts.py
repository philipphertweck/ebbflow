from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ebbflow.api.schemas import AccountOut, AccountPatch
from ebbflow.db import get_session
from ebbflow.models.banking import Account, BalanceSnapshot

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]


def latest_balance(session: Session, account_id: int) -> BalanceSnapshot | None:
    return session.scalar(
        select(BalanceSnapshot)
        .where(BalanceSnapshot.account_id == account_id)
        .order_by(BalanceSnapshot.date.desc())
        .limit(1)
    )


def account_out(session: Session, a: Account) -> AccountOut:
    # shortcut: one query per account; fine for a personal-finance number of accounts.
    snap = latest_balance(session, a.id)
    return AccountOut(
        id=a.id,
        connection_id=a.connection_id,
        name=a.display_name or a.bank_name,
        bank_name=a.bank_name,
        display_name=a.display_name,
        kind=a.kind,
        kind_set_by_user=a.kind_set_by_user,
        currency=a.currency,
        balance_available=a.balance_available,
        transactions_available=a.transactions_available,
        balance=snap.balance if snap else None,
        balance_date=snap.date if snap else None,
    )


@router.get("/accounts")
def list_accounts(session: SessionDep) -> list[AccountOut]:
    return [account_out(session, a) for a in session.scalars(select(Account).order_by(Account.id))]


@router.patch("/accounts/{account_id}")
def patch_account(account_id: int, body: AccountPatch, session: SessionDep) -> AccountOut:
    a = session.get(Account, account_id)
    if a is None:
        raise HTTPException(404, "Unknown account")
    if "display_name" in body.model_fields_set:
        a.display_name = body.display_name or None
    if body.kind is not None:
        a.kind = body.kind.value
        a.kind_set_by_user = True
    session.commit()
    return account_out(session, a)
