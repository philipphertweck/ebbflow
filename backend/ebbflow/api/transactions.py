from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import StringConstraints
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from ebbflow.api.deps import invalid
from ebbflow.api.schemas import (
    SplitOut,
    SplitsIn,
    TransactionCategoryIn,
    TransactionCategoryOut,
    TransactionOut,
    TransactionPage,
    TransactionPatch,
)
from ebbflow.categorize import counterparty_key, learnable, lock, recategorize, upsert_rule
from ebbflow.db import get_session
from ebbflow.models.banking import Account, Category, Transaction, TransactionSplit
from ebbflow.overview import LINES

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]
Search = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=100, pattern=r"^[^\x00]*$")
]


def _out(session: Session, rows: Sequence[tuple[Transaction, Account]]) -> list[TransactionOut]:
    splits: defaultdict[int, list[SplitOut]] = defaultdict(list)
    for part in session.scalars(
        select(TransactionSplit)
        .where(TransactionSplit.transaction_id.in_([t.id for t, _ in rows]))
        .order_by(TransactionSplit.id)
    ):
        splits[part.transaction_id].append(
            SplitOut(category_id=part.category_id, amount=part.amount)
        )
    return [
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
            note=t.note,
            tags=t.tags,
            splits=splits[t.id],
        )
        for t, a in rows
    ]


def _one(session: Session, t: Transaction) -> TransactionOut:
    account = session.get(Account, t.account_id)
    assert account is not None
    return _out(session, [(t, account)])[0]


@router.get("/transactions")
def list_transactions(
    session: SessionDep,
    account_id: int | None = None,
    category_id: int | None = None,
    uncategorized: bool = False,
    date_from: date | None = None,
    date_to: date | None = None,
    q: Search | None = None,
    tag: Search | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TransactionPage:
    where = []
    if account_id is not None:
        where.append(Transaction.account_id == account_id)
    # Subqueries, not joins: a transaction with two matching parts must count once.
    matching = select(LINES.c.transaction_id)
    if category_id is not None:
        where.append(Transaction.id.in_(matching.where(LINES.c.category_id == category_id)))
    if uncategorized:
        where.append(Transaction.id.in_(matching.where(LINES.c.category_id.is_(None))))
    if tag:
        name = func.unnest(Transaction.tags).column_valued("tag")
        where.append(select(name).where(func.lower(name) == func.lower(tag)).exists())
    if date_from is not None:
        where.append(Transaction.booking_date >= date_from)
    if date_to is not None:
        where.append(Transaction.booking_date <= date_to)
    if q:
        where.append(
            or_(
                Transaction.counterparty_name.icontains(q, autoescape=True),
                Transaction.purpose.icontains(q, autoescape=True),
                Transaction.note.icontains(q, autoescape=True),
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
    return TransactionPage(items=_out(session, [(t, a) for t, a in rows]), total=total)


@router.get("/tags")
def list_tags(session: SessionDep) -> list[str]:
    used = session.scalars(select(func.unnest(Transaction.tags)).distinct())
    return sorted(used, key=lambda t: (t.lower(), t))


@router.patch("/transactions/{transaction_id}")
def patch_transaction(
    transaction_id: int, body: TransactionPatch, session: SessionDep
) -> TransactionOut:
    t = session.get(Transaction, transaction_id)
    if t is None:
        raise HTTPException(404, "Unknown transaction")
    if "note" in body.model_fields_set:
        t.note = body.note or None
    if body.tags is not None:
        # The spelling used elsewhere wins; this row is left out so its own can be changed.
        others = select(func.unnest(Transaction.tags)).where(Transaction.id != t.id).distinct()
        known = {name.lower(): name for name in session.scalars(others)}
        tags: dict[str, str] = {}
        for name in body.tags:
            tags.setdefault(name.lower(), known.get(name.lower(), name))
        t.tags = list(tags.values())
    session.commit()
    return _one(session, t)


@router.put("/transactions/{transaction_id}/splits")
def put_splits(transaction_id: int, body: SplitsIn, session: SessionDep) -> TransactionOut:
    # Both locks: no category disappears and no sync changes the amount while we check.
    lock(session)
    t = session.get(Transaction, transaction_id, with_for_update=True)
    if t is None:
        raise HTTPException(404, "Unknown transaction")
    parts = body.parts
    if parts:
        if len(parts) < 2:
            raise invalid("parts", None, "A split needs at least two parts")
        if any(p.amount == 0 or (p.amount > 0) != (t.amount > 0) for p in parts):
            raise invalid("parts", None, "Every part needs the sign of the transaction")
        if sum((p.amount for p in parts), Decimal(0)) != t.amount:
            raise invalid("parts", None, "The parts must add up to the amount")
        known = set(session.scalars(select(Category.id)))
        if any(p.category_id is not None and p.category_id not in known for p in parts):
            raise invalid("parts", None, "Unknown category")
    session.execute(delete(TransactionSplit).where(TransactionSplit.transaction_id == t.id))
    session.add_all(
        TransactionSplit(transaction_id=t.id, category_id=p.category_id, amount=p.amount)
        for p in parts
    )
    session.commit()
    return _one(session, t)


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
