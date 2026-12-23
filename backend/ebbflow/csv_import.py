"""Reads a bank's CSV export; see docs/specs/2026-12-22-m8a-csv-import.md. No I/O, no database."""

import csv
import io
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from ebbflow.categorize import normalize
from ebbflow.domain import TransactionRow

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 50_000
MAX_COLUMNS = 200
_MAX_PREAMBLE = 1000
_MAX_NAME = 64  # every row stores the names in `raw`
_CSV_DELIMITERS = (";", ",", "\t", "|")
_MAX_AMOUNT = Decimal(10) ** 12  # NUMERIC(14,2)

DateFormat = Literal["dd.mm.yyyy", "dd.mm.yy", "yyyy-mm-dd", "dd/mm/yyyy"]
DecimalMark = Literal[",", "."]

_DATES: dict[DateFormat, re.Pattern[str]] = {
    "dd.mm.yyyy": re.compile(r"(?P<d>\d\d?)\.(?P<m>\d\d?)\.(?P<y>\d{4})", re.ASCII),
    "dd.mm.yy": re.compile(r"(?P<d>\d\d?)\.(?P<m>\d\d?)\.(?P<y>\d\d)", re.ASCII),
    "yyyy-mm-dd": re.compile(r"(?P<y>\d{4})-(?P<m>\d\d)-(?P<d>\d\d)(?:[ T].*)?", re.ASCII),
    "dd/mm/yyyy": re.compile(r"(?P<d>\d\d?)/(?P<m>\d\d?)/(?P<y>\d{4})", re.ASCII),
}
_NUMBERS: dict[DecimalMark, re.Pattern[str]] = {
    ",": re.compile(r"(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,(?P<fraction>\d+))?", re.ASCII),
    ".": re.compile(r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.(?P<fraction>\d+))?", re.ASCII),
}
_IBAN = re.compile(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", re.ASCII)
_CODE = re.compile(r"(?<![^+-])[A-Z]{3}|[A-Z]{3}(?![^+-])")  # first or last, next to a sign
_SYMBOLS = {"€": "EUR", "$": "USD", "£": "GBP"}

# Normalized column names, best first. A trailing currency ("Betrag (EUR)") is ignored.
_NAMES: dict[str, tuple[str, ...]] = {
    "date": (
        "buchungstag", "buchungsdatum", "buchung", "booking date", "transaction date", "date",
        "datum", "completed date", "wertstellung", "valutadatum", "valuta", "value date",
    ),
    "value_date": ("wertstellung", "wertstellungsdatum", "valutadatum", "valuta", "value date"),
    "amount": ("betrag", "amount", "umsatz", "transaction amount", "net amount"),
    "debit": ("soll", "debit", "belastung", "paid out", "money out", "withdrawal", "ausgaben"),
    "credit": ("haben", "credit", "gutschrift", "paid in", "money in", "deposit", "einnahmen"),
    "counterparty": (
        "beguenstigter zahlungspflichtiger", "name zahlungsbeteiligter", "auftraggeber empfaenger",
        "zahlungsempfaenger in", "zahlungsempfaenger", "empfaenger", "beguenstigter",
        "auftraggeber", "counterparty name", "counterparty", "payee", "recipient", "merchant",
        "name",
    ),
    "iban": (
        "iban", "iban zahlungsbeteiligter", "kontonummer iban", "counterparty iban",
        "payee iban", "kontonummer",
    ),
    "currency": ("waehrung", "currency", "ccy"),
}  # fmt: skip
_PURPOSES = ("verwendungszweck", "zweck", "purpose", "description", "reference", "memo", "details")
_PURPOSE_FALLBACK = ("buchungstext", "betreff", "note")  # often only the kind of booking


class CsvError(Exception):
    """The file as a whole cannot be used. The message never carries file contents."""


@dataclass
class ColumnMapping:
    date: str | None = None
    value_date: str | None = None
    amount: str | None = None
    debit: str | None = None
    credit: str | None = None
    counterparty: str | None = None
    iban: str | None = None
    purpose: list[str] = field(default_factory=list)
    currency: str | None = None

    def complete(self) -> bool:
        return bool(self.date and (self.amount or (self.debit and self.credit)))

    def columns(self) -> list[str]:
        single = (self.date, self.value_date, self.amount, self.debit, self.credit)
        more = (self.counterparty, self.iban, self.currency)
        return [c for c in (*single, *more, *self.purpose) if c is not None]


@dataclass(frozen=True)
class Table:
    columns: list[str]
    rows: list[tuple[int, list[str]]]  # line in the file (1-based), stripped cells; no blank rows


@dataclass(frozen=True)
class RowError:
    line: int
    column: str | None
    message: str


@dataclass(frozen=True)
class Parsed:
    rows: list[TransactionRow]
    total: int  # rows that are not skipped, readable or not
    skipped: int
    errors: list[RowError]
    date_format: DateFormat
    decimal: DecimalMark | None
    decimal_ambiguous: bool


def _is_date(cell: str) -> bool:
    return any(p.fullmatch(cell) for p in _DATES.values())


class _TooLong(Exception):
    pass


# line, cells, width (the cell count without trailing empty ones, computed once per row)
_Record = tuple[int, list[str], int]


def _records(text: str, delimiter: str) -> Iterator[_Record]:
    # strict: an unclosed quote would otherwise swallow the rest of the file without a word
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    line = 1
    count = 0
    for record in reader:
        cells = [c.strip() for c in record]
        width = next((i for i in range(len(cells), 0, -1) if cells[i - 1]), 0)
        if width:
            count += 1
            if count > MAX_ROWS + _MAX_PREAMBLE:
                raise _TooLong
            yield line, cells, width
        line = reader.line_num + 1


def _fits(head: _Record, row: _Record) -> bool:
    # equal cell counts, or a row that covers every named column and has nothing beyond them
    return len(row[1]) == len(head[1]) or row[2] <= head[2] <= len(row[1])


def _header_at(rows: list[_Record]) -> int | None:
    for i in range(len(rows) - 1):
        head, following = rows[i], rows[i + 1]
        if (
            sum(map(bool, head[1])) >= 3
            and _fits(head, following)
            and not any(map(_is_date, head[1]))  # "period; from; to" lines of the preamble
            and any(map(_is_date, following[1]))
        ):
            return i
    return None


def _unique(names: list[str]) -> list[str]:
    taken: set[str] = set()
    counts: dict[str, int] = {}
    out = []
    for position, raw in enumerate(names, 1):
        base = " ".join(raw.split())[:_MAX_NAME].strip() or f"Column {position}"
        name, n = base, counts.get(base, 1)
        while name in taken:
            n += 1
            name = f"{base} ({n})"
        counts[base] = n
        taken.add(name)
        out.append(name)
    return out


def read(data: bytes) -> Table:
    if len(data) > MAX_BYTES:
        raise CsvError("The file is larger than 5 MB")
    unreadable = CsvError("The file cannot be read as CSV text")
    if b"\x00" in data:  # binary or UTF-16; Postgres refuses NUL as well
        raise unreadable
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            pass
    else:
        raise unreadable
    best: tuple[tuple[int, int], list[_Record]] | None = None
    broken = too_long = False
    for delimiter in _CSV_DELIMITERS:
        if delimiter not in text:
            continue
        try:
            rows = list(_records(text, delimiter))
        except csv.Error:
            broken = True
            continue
        except _TooLong:
            too_long = True
            continue
        start = _header_at(rows)
        if start is None:
            continue
        # the real delimiter gives the most rows the shape of the header
        head = rows[start]
        score = (sum(_fits(head, row) for row in rows[start + 1 :]), head[2])
        if best is None or score > best[0]:
            best = score, rows[start:]
    too_many = CsvError("The file has more than 50,000 rows")
    if best is None:
        if too_long:
            raise too_many
        if broken:
            raise unreadable
        raise CsvError("No header row with transactions below it found")
    header, *rows = best[1]
    if len(rows) > MAX_ROWS:
        raise too_many
    if len(header[1]) > MAX_COLUMNS:
        raise CsvError(f"Too many columns (at most {MAX_COLUMNS})")
    return Table(_unique(header[1]), [(line, cells) for line, cells, _ in rows])


def guess_mapping(columns: list[str]) -> ColumnMapping:
    names: dict[str, str] = {}
    for column in columns:
        key = re.sub(r" (eur|usd|gbp|chf)$", "", normalize(column))
        names.setdefault(key, column)
    used: set[str] = set()

    def take(candidates: tuple[str, ...]) -> str | None:
        for candidate in candidates:
            column = names.get(candidate)
            if column is not None and column not in used:
                used.add(column)
                return column
        return None

    mapping = ColumnMapping(**{target: take(c) for target, c in _NAMES.items()})  # type: ignore[arg-type]
    mapping.purpose = [c for n in _PURPOSES if (c := take((n,)))]
    if not mapping.purpose:
        mapping.purpose = [c for n in _PURPOSE_FALLBACK if (c := take((n,)))]
    return mapping


def _split_amount(cell: str) -> tuple[str, str, str | None]:
    """(sign, digits with separators, currency code), without currency signs and spaces."""
    text = "".join(c for c in cell if not c.isspace() and c not in _SYMBOLS).replace("\u2212", "-")
    code = None
    if m := _CODE.search(text):
        code, text = m[0], text[: m.start()] + text[m.end() :]
    if text[:1] in ("+", "-"):
        return text[0], text[1:], code
    if text[-1:] in ("+", "-"):
        return text[-1], text[:-1], code
    return "", text, code


def _guess_decimal(cells: list[str]) -> DecimalMark | None:
    only = {",": 0, ".": 0}
    either = False
    for cell in cells:
        number = _split_amount(cell)[1]
        fits = [mark for mark, pattern in _NUMBERS.items() if pattern.fullmatch(number)]
        if len(fits) == 1:
            only[fits[0]] += 1
        elif fits and ("," in number or "." in number):
            either = True
    if only[","] or only["."]:
        return "." if only["."] > only[","] else ","
    return None if either else ","


def _guess_date_format(cells: list[str]) -> DateFormat:
    return max(_DATES, key=lambda fmt: sum(bool(_DATES[fmt].fullmatch(c)) for c in cells))


def _date(cell: str, fmt: DateFormat) -> date | None:
    m = _DATES[fmt].fullmatch(cell)
    if m is None:
        return None
    year = int(m["y"])
    try:
        return date(year + 2000 if len(m["y"]) == 2 else year, int(m["m"]), int(m["d"]))
    except ValueError:
        return None


class _Bad(Exception):
    def __init__(self, column: str | None, message: str) -> None:
        self.column = column
        self.message = message


def _checked_date(cell: str, column: str, fmt: DateFormat, today: date) -> date:
    if not cell:
        raise _Bad(column, "Missing date")
    day = _date(cell, fmt)
    if day is None:
        raise _Bad(column, "Unreadable date")
    if not date(1970, 1, 1) <= day <= today + timedelta(days=366):
        raise _Bad(column, "Date out of range")
    return day


def _number(cell: str, column: str, mark: DecimalMark) -> Decimal:
    sign, number, _ = _split_amount(cell)
    m = _NUMBERS[mark].fullmatch(number)
    if m is None:
        raise _Bad(column, "Unreadable amount")
    if len(m["fraction"] or "") > 2:
        raise _Bad(column, "More than two decimals")
    value = Decimal(number.replace("." if mark == "," else ",", "").replace(",", "."))
    if value >= _MAX_AMOUNT:
        raise _Bad(column, "Amount too large")
    return (-value if sign == "-" else value).quantize(Decimal("0.01"))


def _amount(mapping: ColumnMapping, get: dict[str, str], mark: DecimalMark) -> Decimal:
    if mapping.amount:
        if not get[mapping.amount]:
            raise _Bad(mapping.amount, "Missing amount")
        return _number(get[mapping.amount], mapping.amount, mark)
    assert mapping.debit and mapping.credit
    debit, credit = (
        abs(_number(get[c], c, mark)) if get[c] else None for c in (mapping.debit, mapping.credit)
    )
    if debit is None and credit is None:
        raise _Bad(mapping.debit, "Missing amount")
    if debit and credit:
        raise _Bad(mapping.credit, "Both debit and credit are filled")
    if debit:
        return -debit
    return credit if credit is not None else Decimal("0.00")


def _text(cell: str) -> str | None:
    return " ".join(cell.split()) or None


def parse(
    table: Table,
    mapping: ColumnMapping,
    today: date,
    currency: str | None,  # of the account; None while there is none yet
    date_format: DateFormat | None = None,
    decimal: DecimalMark | None = None,
) -> Parsed:
    index = {name: i for i, name in enumerate(table.columns)}
    used = dict.fromkeys(mapping.columns())
    if any(c not in index for c in used):
        raise CsvError("The mapping names a column the file does not have")

    def cell(cells: list[str], column: str) -> str:
        i = index[column]
        return cells[i] if i < len(cells) else ""

    def filled(column: str | None) -> list[str]:
        return [v for _, cells in table.rows if column and (v := cell(cells, column))]

    fmt = date_format or _guess_date_format(filled(mapping.date))
    amount_columns = [mapping.amount] if mapping.amount else [mapping.debit, mapping.credit]
    mark = decimal or _guess_decimal([v for c in amount_columns for v in filled(c)])
    ambiguous = decimal is None and mark is None
    if not mapping.complete():
        return Parsed([], 0, 0, [], fmt, mark, ambiguous)
    assert mapping.date
    purposes = list(dict.fromkeys(mapping.purpose))  # once: the list comes from the request
    rows: list[TransactionRow] = []
    errors: list[RowError] = []
    total = skipped = 0
    dates = [_date(cell(cells, mapping.date), fmt) for _, cells in table.rows]
    last_dated = max((i for i, day in enumerate(dates) if day), default=len(dates))
    for i, (line, cells) in enumerate(table.rows):
        get = {c: cell(cells, c) for c in used}
        # totals and footers: no date and no amount, or closing lines without a digit for a date
        closing = i > last_dated and not any(c.isdigit() for c in get[mapping.date])
        if closing or (dates[i] is None and not any(get[c] for c in amount_columns if c)):
            skipped += 1
            continue
        total += 1
        if mark is None:
            continue
        try:
            if any(cells[len(table.columns) :]):
                raise _Bad(None, "Too many cells")
            booking = _checked_date(get[mapping.date], mapping.date, fmt, today)
            value_date = None
            if mapping.value_date and get[mapping.value_date]:
                column = mapping.value_date
                value_date = _checked_date(get[column], column, fmt, today)
            amount = _amount(mapping, get, mark)
            stated = None  # by the row itself: its currency column or a code next to the amount
            if mapping.currency and (value := get[mapping.currency]):
                stated = _SYMBOLS.get(value, value.upper())
                if currency and stated != currency:
                    raise _Bad(mapping.currency, "Currency differs from the account")
            for name in amount_columns:
                if name and (code := _split_amount(get[name])[2]):
                    if code != (stated or currency or code):
                        raise _Bad(name, "Currency differs from the account")
                    stated = code
        except _Bad as bad:
            errors.append(RowError(line, bad.column, bad.message))
            continue
        name = _text(get[mapping.counterparty]) if mapping.counterparty else None
        iban = "".join(get[mapping.iban].split()).upper() if mapping.iban else ""
        rows.append(
            TransactionRow(
                booking_date=booking,
                value_date=value_date,
                amount=amount,
                currency=(stated or currency or "EUR")[:3],
                counterparty_name=name[:255] if name else None,
                counterparty_iban=iban if _IBAN.fullmatch(iban) else None,
                purpose=_text(" ".join(get[c] for c in purposes)),
                raw=dict(zip(table.columns, cells, strict=False)),
            )
        )
    return Parsed(rows, total, skipped, errors, fmt, mark, ambiguous)
