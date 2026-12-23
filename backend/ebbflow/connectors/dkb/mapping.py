import re
from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from xml.etree.ElementTree import Element

from defusedxml import ElementTree

from ebbflow.domain import TransactionRow

_MT940_USED = {
    "date",
    "entry_date",
    "amount",
    "applicant_name",
    "applicant_iban",
    "gvc_applicant_iban",
    "purpose",
}
# fints.utils.mt940_to_array does not set mt940's applicant_iban option, so the library prepends the
# IBAN from ?31 to applicant_name. shortcut: split only German IBANs (fixed 22 chars).
_DE_IBAN_PREFIX = re.compile(r"^(DE\d{20})(.*)$", re.DOTALL)


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_json_safe(v) for v in value]
    return str(value)  # Decimal, mt940 Amount, ...


def rows_from_mt940(transactions: Iterable[Any], currency: str) -> list[TransactionRow]:
    rows: list[TransactionRow] = []
    for tx in transactions:
        d = tx.data
        value_date = d.get("date")
        booking = d.get("entry_date") or value_date
        name = d.get("applicant_name") or None
        iban = d.get("applicant_iban") or d.get("gvc_applicant_iban") or None
        if iban is None and name and (m := _DE_IBAN_PREFIX.match(name)):
            iban, name = m.group(1), m.group(2).strip() or None
        rows.append(
            TransactionRow(
                booking_date=booking,
                value_date=value_date,
                amount=Decimal(d["amount"].amount),
                currency=currency,
                counterparty_name=name,
                counterparty_iban=iban,
                purpose=d.get("purpose") or None,
                raw={str(k): _json_safe(v) for k, v in d.items() if k not in _MT940_USED},
            )
        )
    return rows


def _local(el: Element) -> str:
    # copies only the name: splitting would copy a (hostile, huge) namespace for every element
    return el.tag[el.tag.rfind("}") + 1 :]


def _child(el: Element | None, *path: str) -> Element | None:
    for name in path:
        if el is None:
            return None
        el = next((c for c in el if _local(c) == name), None)
    return el


def _desc(el: Element, name: str) -> Element | None:
    return next((e for e in el.iter() if _local(e) == name), None)


def _text(el: Element | None) -> str | None:
    return el.text.strip() if el is not None and el.text and el.text.strip() else None


def _day(el: Element | None) -> date | None:
    day = _text(_child(el, "Dt")) or _text(_child(el, "DtTm"))
    return date.fromisoformat(day[:10]) if day else None


def camt_status(ntry: Element) -> str | None:
    sts = _child(ntry, "Sts")
    return _text(_child(sts, "Cd")) or _text(sts)


def camt_row(ntry: Element) -> TransactionRow | None:
    """None for an entry that is not booked or lacks its amount or booking date."""
    status = camt_status(ntry)
    # shortcut: a missing Sts counts as booked (we only pass booked streams); upgrade if
    # a bank mixes pending entries into the booked stream without Sts.
    if status is not None and status != "BOOK":
        return None
    amt = _child(ntry, "Amt")
    booking = _day(_child(ntry, "BookgDt"))
    if amt is None or booking is None or _text(amt) is None:
        return None
    debit = _text(_child(ntry, "CdtDbtInd")) == "DBIT"
    amount = Decimal(_text(amt) or "0")
    party_tag, acct_tag = ("Cdtr", "CdtrAcct") if debit else ("Dbtr", "DbtrAcct")
    parties = _desc(ntry, "RltdPties")
    rmt = _desc(ntry, "RmtInf")
    lines = [
        t for u in (rmt if rmt is not None else []) if _local(u) == "Ustrd" and (t := _text(u))
    ]
    return TransactionRow(
        booking_date=booking,
        value_date=_day(_child(ntry, "ValDt")),
        amount=-amount if debit else amount,
        currency=amt.get("Ccy", "EUR"),
        counterparty_name=_text(_child(parties, party_tag, "Nm")),
        counterparty_iban=_text(_child(parties, acct_tag, "Id", "IBAN")),
        purpose=" ".join(lines) or None,
        raw={"source": "camt", "status": status, "debit": debit},
        bank_id=_text(_child(ntry, "AcctSvcrRef")),
    )


def rows_from_camt(xml: bytes) -> list[TransactionRow]:
    root = ElementTree.fromstring(xml)
    entries = (e for e in root.iter() if _local(e) == "Ntry")
    return [row for ntry in entries if (row := camt_row(ntry)) is not None]
