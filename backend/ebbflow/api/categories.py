from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ebbflow.api.deps import invalid
from ebbflow.api.schemas import (
    CategoryCreate,
    CategoryOut,
    CategoryPatch,
    CategoryRuleCreate,
    CategoryRuleOut,
)
from ebbflow.categorize import lock, normalize, recategorize, upsert_rule
from ebbflow.db import get_session
from ebbflow.models.banking import Category, CategoryRule, Transaction

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]


def category_out(c: Category) -> CategoryOut:
    return CategoryOut.model_validate(c, from_attributes=True)


def rule_out(r: CategoryRule) -> CategoryRuleOut:
    return CategoryRuleOut.model_validate(r, from_attributes=True)


@router.get("/categories")
def list_categories(session: SessionDep) -> list[CategoryOut]:
    rows = session.scalars(select(Category).order_by(Category.kind, Category.id))
    return [category_out(c) for c in rows]


@router.post("/categories", status_code=201)
def create_category(body: CategoryCreate, session: SessionDep) -> CategoryOut:
    c = Category(name=body.name, kind=body.kind.value)
    session.add(c)
    session.commit()
    return category_out(c)


@router.patch("/categories/{category_id}")
def patch_category(category_id: int, body: CategoryPatch, session: SessionDep) -> CategoryOut:
    c = session.get(Category, category_id)
    if c is None:
        raise HTTPException(404, "Unknown category")
    if body.name is None and c.key is None:
        raise invalid("name", None, "An own category needs a name")
    c.name = body.name
    session.commit()
    return category_out(c)


@router.delete("/categories/{category_id}", status_code=204)
def delete_category(category_id: int, session: SessionDep) -> None:
    lock(session)
    c = session.get(Category, category_id)
    if c is None:
        raise HTTPException(404, "Unknown category")
    if c.key is not None:
        raise HTTPException(409, "Built-in categories cannot be deleted")
    # Also the user-set rows: without their category they are automatic again.
    session.execute(
        update(Transaction)
        .where(Transaction.category_id == category_id)
        .values(category_id=None, category_source=None)
    )
    session.delete(c)  # its rules go with it (ON DELETE CASCADE)
    session.flush()
    recategorize(session)
    session.commit()


@router.get("/category-rules")
def list_rules(session: SessionDep) -> list[CategoryRuleOut]:
    return [rule_out(r) for r in session.scalars(select(CategoryRule).order_by(CategoryRule.id))]


@router.post("/category-rules", status_code=201)
def create_rule(body: CategoryRuleCreate, session: SessionDep) -> CategoryRuleOut:
    lock(session)
    pattern = normalize(body.pattern)
    if not pattern:
        raise invalid("pattern", None, "Pattern needs a letter or digit")
    if session.get(Category, body.category_id) is None:
        raise invalid("category_id", None, "Unknown category")
    out = rule_out(upsert_rule(session, "text", pattern, body.category_id))
    recategorize(session)
    session.commit()
    return out


@router.delete("/category-rules/{rule_id}", status_code=204)
def delete_rule(rule_id: int, session: SessionDep) -> None:
    lock(session)
    rule = session.get(CategoryRule, rule_id)
    if rule is None:
        raise HTTPException(404, "Unknown rule")
    session.delete(rule)
    session.flush()
    recategorize(session)
    session.commit()
