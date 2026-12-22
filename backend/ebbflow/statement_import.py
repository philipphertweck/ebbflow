"""Reads camt.052/053, MT940 and OFX files; see docs/specs/2026-12-22-m10-import-formats.md.

No I/O, no database. The files are untrusted: everything has to be read in linear time, and what
cannot be read completely is refused as a whole.
"""

import html
import logging
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Literal
from xml.etree.ElementTree import Element, TreeBuilder

import mt940
from defusedxml import ElementTree

from ebbflow.connectors.dkb.mapping import (
    _child,
    _day,
    _local,
    _text,
    camt_row,
    camt_status,
    rows_from_mt940,
)
from ebbflow.csv_import import _IBAN, MAX_BYTES, MAX_ROWS
from ebbflow.domain import TransactionRow

Format = Literal["csv", "camt", "mt940", "ofx"]
NAMES: dict[Format, str] = {"csv": "CSV", "camt": "camt", "mt940": "MT940", "ofx": "OFX"}

# the parser logs the lines it cannot read, which would put bank data into the log
logging.getLogger("mt940").setLevel(logging.CRITICAL + 1)

_MAX_AMOUNT = Decimal(10) ** 12  # NUMERIC(14,2)
_CENT = Decimal("0.01")
_XML_AMOUNT = re.compile(r"\+?(?=\.?\d)\d{0,30}(?:\.\d{0,30})?", re.ASCII)
_OFX_AMOUNT = re.compile(r"[+-]?(?=[.,]?\d)\d{0,30}(?:[.,]\d{0,30})?", re.ASCII)
_OFX_DATE = re.compile(r"(\d{4})(\d\d)(\d\d)", re.ASCII)
_OFX_TAG = re.compile(r"<(/?)([A-Za-z0-9._]{1,40})>")
_MT940_BOOKING = re.compile(r"^:\n?61[A-Z]?:", re.MULTILINE)
_MAX_DETAIL = 5_000  # characters; the parser itself cuts one :86: after about 600


class StatementError(Exception):
    """The file cannot be used. The message never carries file contents."""


@dataclass(frozen=True)
class Statement:
    rows: list[TransactionRow]  # currency is empty where neither row nor file states one
    currency: str | None
    iban: str | None
    balance: Decimal | None
    balance_date: date | None
    skipped: int = 0


def detect(data: bytes) -> Format:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        head = data[:8192].decode("utf-16", "ignore")
    else:
        head = data[:4096].removeprefix(b"\xef\xbb\xbf").decode("latin-1")
    head = head.lstrip()
    if head.startswith("OFXHEADER"):
        return "ofx"
    if re.match(r"<[A-Za-z?!]", head):
        return "ofx" if "<OFX>" in head or "<?OFX" in head else "camt"
    lines = head.replace("@@", "\n").replace("\r", "\n")
    if re.search(r"^(?::20:|\{1:)", lines, re.MULTILINE):
        return "mt940"
    return "csv"


def read(data: bytes, fmt: Format, today: date) -> Statement:
    if len(data) > MAX_BYTES:
        raise StatementError("The file is larger than 5 MB")
    reader = {"camt": _camt, "mt940": _mt940, "ofx": _ofx}[fmt]
    try:
        statement = reader(data, today)
    except StatementError:
        raise
    except Exception:  # noqa: BLE001 - third-party parsers on hostile input raise all kinds
        raise StatementError(f"The file cannot be read as {NAMES[fmt]}") from None
    day = statement.balance_date
    # one day of slack, as for a balance entered by the user
    if day and not date(1970, 1, 1) <= day <= today + timedelta(days=1):
        raise StatementError("Balance date out of range")
    return statement


def _bad(number: int, what: str) -> StatementError:
    return StatementError(f"Transaction {number}: {what}")


def _cents(value: Decimal, where: str) -> Decimal:
    if value.copy_abs() >= _MAX_AMOUNT:
        raise StatementError(f"{where}: amount too large")
    cents = value.quantize(_CENT)
    if cents != value:
        raise StatementError(f"{where}: more than two decimals")
    return cents


def _checked_row(row: TransactionRow, number: int, today: date) -> TransactionRow:
    for day in (row.booking_date, row.value_date):
        if day and not date(1970, 1, 1) <= day <= today + timedelta(days=366):
            raise _bad(number, "date out of range")
    name = " ".join((row.counterparty_name or "").split())
    iban = "".join((row.counterparty_iban or "").split()).upper()
    if "\x00" in f"{name}{row.purpose}{row.bank_id}":
        raise _bad(number, "unreadable text")
    return replace(
        row,
        amount=_cents(row.amount, f"Transaction {number}"),
        counterparty_name=name[:255] or None,
        counterparty_iban=iban if _IBAN.fullmatch(iban) else None,
    )


def _iban(value: str) -> str | None:
    """The value as an IBAN, only with a valid checksum."""
    iban = "".join(value.split()).upper()
    if not _IBAN.fullmatch(iban):
        return None
    return iban if int("".join(str(int(c, 36)) for c in iban[4:] + iban[:4])) % 97 == 1 else None


def _one(values: set[str], several: str) -> str | None:
    if len(values) > 1:
        raise StatementError(f"The file contains several {several}")
    return next(iter(values), None)


def _currency(values: set[str]) -> str | None:
    currency = _one({v.strip().upper() for v in values}, "currencies")
    if currency is not None and not re.fullmatch(r"[A-Z]{3}", currency):
        raise StatementError("Unreadable currency")
    return currency


def _latest(balances: list[tuple[date, Decimal]]) -> tuple[date | None, Decimal | None]:
    # the last one of the latest day
    return max(reversed(balances), key=lambda b: b[0]) if balances else (None, None)


def _statement(
    rows: list[TransactionRow],
    currencies: set[str],
    iban: str | None,
    balances: list[tuple[date, Decimal]],
    skipped: int = 0,
) -> Statement:
    if len(rows) > MAX_ROWS:
        raise StatementError("The file has more than 50,000 transactions")
    currency = _currency(currencies)
    day, balance = _latest(balances)
    rows = [replace(r, currency=currency or "") for r in rows]
    return Statement(rows, currency, iban, balance, day, skipped)


# camt


class _Builder(TreeBuilder):
    # the XML parser copies the namespace into every element name: quadratic when it is huge
    def start_ns(self, prefix: str, uri: str) -> None:
        if len(uri) > 200:
            raise ValueError("namespace too long")


def _xml(data: bytes) -> Element:
    parser = ElementTree.XMLParser(target=_Builder(), forbid_dtd=True)
    parser.feed(data)
    root: Element = parser.close()
    return root


def _xml_amount(el: Element | None, where: str) -> Decimal:
    text = _text(el)
    if text is None:
        raise StatementError(f"{where}: missing amount")
    if not _XML_AMOUNT.fullmatch(text):
        raise StatementError(f"{where}: unreadable amount")
    return _cents(Decimal(text), where)


def _camt(data: bytes, today: date) -> Statement:
    root = _xml(data)
    statements = [
        s
        for report in root
        if _local(report).startswith(("BkToCstmrStmt", "BkToCstmrAcctRpt"))
        for s in report
        if _local(s) in ("Stmt", "Rpt")
    ]
    if not statements:
        raise StatementError("No camt.052 or camt.053 statement found in the file")
    entries = [e for s in statements for e in s if _local(e) == "Ntry"]
    if len(entries) != sum(_local(e) == "Ntry" for e in root.iter()):
        raise StatementError("The file cannot be read as camt")  # nothing may be dropped
    if len(entries) > MAX_ROWS:
        raise StatementError("The file has more than 50,000 transactions")

    accounts: set[str] = set()
    currencies: set[str] = set()
    balances: list[tuple[date, Decimal]] = []
    ibans: set[str] = set()
    for statement in statements:
        account = _child(statement, "Acct")
        iban = _text(_child(account, "Id", "IBAN"))
        identity = iban or _text(_child(account, "Id", "Othr", "Id"))
        if identity:
            accounts.add("".join(identity.split()).upper())
        if iban and (valid := _iban(iban)):
            ibans.add(valid)
        if currency := _text(_child(account, "Ccy")):
            currencies.add(currency)
        for bal in (e for e in statement if _local(e) == "Bal"):
            if _text(_child(bal, "Tp", "CdOrPrtry", "Cd")) != "CLBD":
                continue
            amt = _child(bal, "Amt")
            amount = _xml_amount(amt, "Balance")
            side = _text(_child(bal, "CdtDbtInd"))
            day = _day(_child(bal, "Dt"))
            if side not in ("CRDT", "DBIT") or day is None:
                raise StatementError("Unreadable balance")
            assert amt is not None
            if currency := amt.get("Ccy"):
                currencies.add(currency)
            balances.append((day, -amount if side == "DBIT" else amount))
    _one(accounts, "accounts")

    rows: list[TransactionRow] = []
    skipped = 0
    for number, ntry in enumerate(entries, 1):
        if camt_status(ntry) not in (None, "BOOK"):
            skipped += 1
            continue
        amt = _child(ntry, "Amt")
        _xml_amount(amt, f"Transaction {number}")
        if _text(_child(ntry, "CdtDbtInd")) not in ("CRDT", "DBIT"):
            raise _bad(number, "unreadable amount")
        try:
            row = camt_row(ntry)
        except ValueError:
            raise _bad(number, "unreadable date") from None
        if row is None:
            raise _bad(number, "missing date")
        assert amt is not None
        if currency := amt.get("Ccy"):
            currencies.add(currency)
        rows.append(_checked_row(row, number, today))
    return _statement(rows, currencies, next(iter(ibans), None), balances, skipped)


# MT940


def _decode(data: bytes) -> str:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252")
    if "\x00" in text:
        raise ValueError("NUL")
    return text


class _Transactions(mt940.models.Transactions):
    # The parser appends every further detail tag to the transaction's strings, and which tags
    # start a new transaction is its own business: limiting the strings keeps that linear.
    def _update_transaction(self, result: dict[str, Any]) -> None:
        super()._update_transaction(result)
        data = self.transactions[-1].data
        if any(isinstance(v, str) and len(v) > _MAX_DETAIL for v in (data.get(k) for k in result)):
            raise StatementError("The file cannot be read as MT940")


def _mt940(data: bytes, today: date) -> Statement:
    text = _decode(data).replace("@@", "\n").replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(mt940.models.Transactions.strip(text.split("\n")))  # as the parser sees it

    entries = len(_MT940_BOOKING.findall(text))
    if entries > MAX_ROWS:
        raise StatementError("The file has more than 50,000 transactions")

    blocks = [b for b in re.split(r"^(?=:20:)", text, flags=re.MULTILINE) if b.startswith(":20:")]
    if not blocks:
        raise StatementError("No MT940 statement found in the file")
    accounts: set[str] = set()
    ibans: set[str] = set()
    currencies: set[str] = set()
    balances: list[tuple[date, Decimal]] = []
    rows: list[TransactionRow] = []
    for block in blocks:
        parsed = _Transactions()
        parsed.parse(block.replace("-0000", "+0000"))  # as fints.utils.mt940_to_array does
        final = parsed.data.get("final_closing_balance")
        if final is None and "intermediate_closing_balance" not in parsed.data:
            raise StatementError("The statement is incomplete")  # cut off
        if final is not None:
            balances.append((final.date, _cents(final.amount.amount, "Balance")))
        currencies.update(
            v.amount.currency or ""
            for v in parsed.data.values()
            if isinstance(v, mt940.models.Balance) and isinstance(v.amount, mt940.models.Amount)
        )
        # an IBAN, maybe with currency or BIC around it, or bank code/account number
        if value := "".join(str(parsed.data.get("account_identification") or "").split()).upper():
            found = (_iban(p) or _iban(p[:-3]) for p in value.split("/"))
            iban = next((i for i in found if i), None)
            if iban:
                ibans.add(iban)
            accounts.add(iban or value)
        transactions = [t for t in parsed if "amount" in t.data]
        for tx, row in zip(transactions, rows_from_mt940(transactions, ""), strict=True):
            # RC takes a credit back; the parser leaves it positive
            if str(tx.data.get("status")).upper() == "RC":
                row = replace(row, amount=-abs(row.amount))
            rows.append(_checked_row(row, len(rows) + 1, today))
    if len(rows) != entries:
        raise StatementError("The file cannot be read as MT940")  # nothing may be dropped
    _one(accounts, "accounts")
    return _statement(rows, currencies, next(iter(ibans), None), balances)


# OFX

# ("open", name, ""), ("value", name, text), ("close", name, "")
_Event = tuple[str, str, str]


def _sgml_events(text: str) -> Iterator[_Event]:
    start = text.find("<OFX>")
    if start < 0:
        raise StatementError("No bank statement found in the file")
    parts = _OFX_TAG.split(text[start:])  # "", slash, name, text behind it, slash, ...
    for slash, name, behind in zip(parts[1::3], parts[2::3], parts[3::3], strict=True):
        value = html.unescape(behind.strip())
        if slash:
            yield "close", name.upper(), ""
        elif value:  # a leaf; SGML leaves it unclosed
            yield "value", name.upper(), value
        else:
            yield "open", name.upper(), ""


def _element_events(root: Element) -> Iterator[_Event]:
    yield "open", _local(root).upper(), ""
    stack = [(root, iter(root))]
    while stack:
        element, children = stack[-1]
        child = next(children, None)
        if child is None:
            stack.pop()
            yield "close", _local(element).upper(), ""
        elif len(child):
            stack.append((child, iter(child)))
            yield "open", _local(child).upper(), ""
        else:
            yield "value", _local(child).upper(), (child.text or "").strip()


_OFX_ACCOUNT = ("BANKACCTFROM", "CCACCTFROM")
_OFX_PREFIXES = ("PAYEE", "BANKACCTTO", "CCACCTTO", "CURRENCY", "ORIGCURRENCY")


def _ofx_date(value: str | None, number: int | None) -> date:
    where = "Balance" if number is None else f"Transaction {number}"
    if not value:
        raise StatementError(f"{where}: missing date")
    try:
        m = _OFX_DATE.match(value)
        assert m
        return date(int(m[1]), int(m[2]), int(m[3]))  # the written day, whatever the time zone
    except (AssertionError, ValueError):
        raise StatementError(f"{where}: unreadable date") from None


def _ofx_amount(value: str | None, where: str) -> Decimal:
    if not value:
        raise StatementError(f"{where}: missing amount")
    if not _OFX_AMOUNT.fullmatch(value):
        raise StatementError(f"{where}: unreadable amount")
    return _cents(Decimal(value.replace(",", ".")), where)


def _ofx_row(tx: dict[str, str], number: int, today: date) -> TransactionRow:
    value_date = tx.get("DTAVAIL")
    row = TransactionRow(
        booking_date=_ofx_date(tx.get("DTPOSTED"), number),
        value_date=_ofx_date(value_date, number) if value_date else None,
        amount=_ofx_amount(tx.get("TRNAMT"), f"Transaction {number}"),
        currency="",
        counterparty_name=tx.get("NAME") or tx.get("PAYEE.NAME"),
        counterparty_iban=tx.get("BANKACCTTO.ACCTID"),
        purpose=tx.get("MEMO") or None,
        raw={"source": "ofx", **tx},
        bank_id=tx.get("FITID"),
    )
    return _checked_row(row, number, today)


def _ofx(data: bytes, today: date) -> Statement:
    head = data[:200].removeprefix(b"\xef\xbb\xbf").lstrip()
    if head.startswith((b"<?", b"\xff\xfe", b"\xfe\xff")):
        events = _element_events(_xml(data))
    else:
        events = _sgml_events(_decode(data))

    stack: list[str] = []
    open_names: Counter[str] = Counter()  # "inside X?" without searching the stack
    accounts: set[str] = set()
    ibans: set[str] = set()
    currencies: set[str] = set()
    foreign: set[str] = set()
    balances: list[tuple[date, Decimal]] = []
    rows: list[TransactionRow] = []
    tx: dict[str, str] | None = None
    account: dict[str, str] = {}
    balance: dict[str, str] = {}
    statements = skipped = 0
    complete = False
    for kind, name, value in events:
        if name == "INVSTMTRS":
            raise StatementError("Investment statements are not supported")
        if kind == "open":
            stack.append(name)
            open_names[name] += 1
            if name == "STMTTRN":
                if tx is not None:
                    raise StatementError("The statement is incomplete")
                tx = {}
            elif name in _OFX_ACCOUNT:
                account = {}
            elif name == "LEDGERBAL":
                balance = {}
        elif kind == "value":
            if name == "STMTTRN":
                raise StatementError("The file cannot be read as OFX")
            if tx is not None:
                prefix = next((p for p in _OFX_PREFIXES if open_names[p]), None)
                tx.setdefault(f"{prefix}.{name}" if prefix else name, value)
            elif open_names["BANKACCTFROM"] or open_names["CCACCTFROM"]:
                account[name] = value
            elif open_names["LEDGERBAL"]:
                balance[name] = value
            elif name == "CURDEF":
                currencies.add(value)
        else:
            if not open_names[name]:
                if name == "STMTTRN":
                    raise StatementError("The statement is incomplete")
                continue  # the closing tag of a leaf
            while True:  # also ends what an empty leaf has opened
                closed = stack.pop()
                open_names[closed] -= 1
                if closed == name:
                    break
                if closed == "STMTTRN":
                    raise StatementError("The statement is incomplete")
            if name == "STMTTRN":
                assert tx is not None
                if len(rows) >= MAX_ROWS:
                    raise StatementError("The file has more than 50,000 transactions")
                rows.append(_ofx_row(tx, len(rows) + 1, today))
                if symbol := tx.get("CURRENCY.CURSYM"):  # the amount is in this currency
                    foreign.add(symbol)
                tx = None
            elif name == "STMTTRNP":
                skipped += 1
            elif name in _OFX_ACCOUNT and account.get("ACCTID"):
                number = "".join(account["ACCTID"].split()).upper()
                accounts.add(f"{number}/{account.get('ACCTTYPE', '')}")
                if iban := _iban(number):
                    ibans.add(iban)
            elif name == "LEDGERBAL":
                amount = _ofx_amount(balance.get("BALAMT"), "Balance")
                balances.append((_ofx_date(balance.get("DTASOF"), None), amount))
            elif name in ("STMTRS", "CCSTMTRS"):
                statements += 1
            elif name == "OFX":
                complete = True
    if not complete or tx is not None:
        raise StatementError("The statement is incomplete")
    if not statements:
        raise StatementError("No bank statement found in the file")
    _one(accounts, "accounts")
    statement = _statement(rows, currencies, next(iter(ibans), None), balances, skipped)
    _currency(currencies | foreign)  # an entry in another currency than the account
    return statement
