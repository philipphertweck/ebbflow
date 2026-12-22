"""Decides the category of a transaction; see docs/specs/2026-12-21-m4-categorization.md."""

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import bindparam, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ebbflow.default_rules import DEFAULT_RULES
from ebbflow.models.banking import Account, Category, CategoryRule, Transaction

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
# Payment services stand for many merchants, so their name says nothing about the category.
_PAYMENT_SERVICES = frozenset(
    {
        "paypal",
        "klarna",
        "sumup",
        "zettle",
        "izettle",
        "stripe",
        "adyen",
        "mollie",
        "unzer",
        "payone",
        "nexi",
        "worldline",
        "concardis",
        "skrill",
        "ratepay",
        "billpay",
        "sofort",
        "giropay",
        "paydirekt",
    }
)
_LOCK = 0x45626266  # advisory lock key, "Ebbf"


def normalize(text: str) -> str:
    lowered = unicodedata.normalize("NFC", text).lower().translate(_UMLAUTS)
    return " ".join(re.findall(r"[^\W_]+", lowered))


def counterparty_key(name: str | None) -> str | None:
    words = normalize(name or "").split()
    # Words with digits are branch numbers and the like, unless there is nothing else.
    kept = [w for w in words if not any(c.isdigit() for c in w)]
    return " ".join(kept or words) or None


def learnable(name: str | None) -> bool:
    key = counterparty_key(name)
    return key is not None and _PAYMENT_SERVICES.isdisjoint(key.split())


def _iban(value: str) -> str:
    return "".join(value.split()).upper()


@dataclass(frozen=True)
class Rules:
    """Rules ready for matching; patterns are padded with spaces and ordered longest first."""

    counterparty: Mapping[str, int]
    text: list[tuple[str, int]]
    own_ibans: frozenset[str]
    transfer_id: int | None
    defaults: list[tuple[str, int, bool]]  # pattern, category id, positive amounts only
    built_ins: Mapping[str, int]  # key -> id, for the connector's category hints


def _longest_first(pattern: str) -> tuple[int, str]:
    return -len(pattern), pattern


def prepare(
    counterparty: Mapping[str, int],
    text: Mapping[str, int],
    own_ibans: Iterable[str],
    built_ins: Mapping[str, tuple[int, str]],  # key -> (id, kind)
) -> Rules:
    defaults = {
        pattern: (built_ins[key][0], built_ins[key][1] == "income")
        for key, patterns in DEFAULT_RULES.items()
        if key in built_ins
        for pattern in patterns
    }
    return Rules(
        counterparty=counterparty,
        text=[(f" {p} ", text[p]) for p in sorted(text, key=_longest_first)],
        own_ibans=frozenset(_iban(i) for i in own_ibans),
        transfer_id=built_ins["transfer"][0] if "transfer" in built_ins else None,
        defaults=[(f" {p} ", *defaults[p]) for p in sorted(defaults, key=_longest_first)],
        built_ins={key: category_id for key, (category_id, _) in built_ins.items()},
    )


def match(
    rules: Rules,
    amount: Decimal,
    name: str | None,
    iban: str | None,
    purpose: str | None,
    hint: str | None = None,
) -> tuple[int | None, str | None]:
    """(category_id, source) for a transaction the user has not set; first hit wins."""
    key = counterparty_key(name)
    if key is not None and key in rules.counterparty:
        return rules.counterparty[key], "rule"
    texts = [f" {normalize(name or '')} ", f" {normalize(purpose or '')} "]
    for pattern, category_id in rules.text:
        if pattern in texts[0] or pattern in texts[1]:
            return category_id, "rule"
    if iban and rules.transfer_id is not None and _iban(iban) in rules.own_ibans:
        return rules.transfer_id, "default"
    if hint is not None and hint in rules.built_ins:
        return rules.built_ins[hint], "default"
    positive = amount > 0
    for text in texts:  # counterparty first, then purpose
        for pattern, category_id, income_only in rules.defaults:
            if pattern in text and (positive or not income_only):
                return category_id, "default"
    return None, None


def lock(session: Session) -> None:
    """Serialise rule changes and recomputation until the transaction ends.

    Without it a sync could overwrite the result of a newer rule with one it loaded before.
    Take it before writing anything the recomputation also writes, or the two can deadlock.
    """
    session.execute(select(func.pg_advisory_xact_lock(_LOCK)))


def _load(session: Session) -> Rules:
    by_match: dict[str, dict[str, int]] = {"counterparty": {}, "text": {}}
    for kind, pattern, category_id in session.execute(
        select(CategoryRule.match, CategoryRule.pattern, CategoryRule.category_id)
    ):
        by_match[kind][pattern] = category_id
    built_ins = {
        key: (category_id, kind)
        for key, category_id, kind in session.execute(
            select(Category.key, Category.id, Category.kind).where(Category.key.is_not(None))
        )
        if key is not None
    }
    ibans = [
        value
        for row in session.execute(select(Account.external_id, Account.iban))
        for value in row
        if value
    ]
    return prepare(by_match["counterparty"], by_match["text"], ibans, built_ins)


def upsert_rule(session: Session, match: str, pattern: str, category_id: int) -> CategoryRule:
    stmt = insert(CategoryRule).values(match=match, pattern=pattern, category_id=category_id)
    return session.scalars(
        stmt.on_conflict_do_update(
            index_elements=["match", "pattern"], set_={"category_id": stmt.excluded.category_id}
        ).returning(CategoryRule),
        execution_options={"populate_existing": True},
    ).one()


def recategorize(session: Session) -> int:
    """Recompute every category the user did not set. Returns changed rows; does not commit."""
    lock(session)
    rules = _load(session)
    t = Transaction
    automatic = t.category_source.is_distinct_from("user")
    rows = session.execute(
        select(
            t.id,
            t.amount,
            t.counterparty_name,
            t.counterparty_iban,
            t.purpose,
            t.category_hint,
            t.category_id,
            t.category_source,
        )
        .where(automatic)
        .order_by(t.id)
    )
    changed = []
    for tx_id, amount, name, iban, purpose, hint, old_id, old_source in rows:
        category_id, source = match(rules, amount, name, iban, purpose, hint)
        if (category_id, source) != (old_id, old_source):
            changed.append({"tx_id": tx_id, "new_id": category_id, "new_source": source})
    if changed:
        table = Transaction.__table__
        session.connection().execute(
            update(Transaction.__table__)  # type: ignore[arg-type]
            # Checked again here: the user may have set the row since it was read.
            .where(table.c.id == bindparam("tx_id"), automatic)
            .values(category_id=bindparam("new_id"), category_source=bindparam("new_source")),
            changed,
        )
    return len(changed)
