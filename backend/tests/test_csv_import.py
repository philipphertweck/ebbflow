import time
from datetime import date
from decimal import Decimal

import pytest

from ebbflow import csv_import as c
from tests import csv_files as files

TODAY = date(2026, 12, 21)


def parse(data: bytes, currency: str | None = "EUR", **kw: str) -> tuple[c.Table, c.Parsed]:
    table = c.read(data)
    return table, c.parse(table, c.guess_mapping(table.columns), TODAY, currency, **kw)  # type: ignore[arg-type]


def table_of(rows: str, header: str = "Datum;Betrag;Zweck") -> bytes:
    return f"{header}\n{rows}\n".encode()


def amounts(p: c.Parsed) -> list[Decimal]:
    return [r.amount for r in p.rows]


def test_german_giro_preamble_cp1252() -> None:
    table, p = parse(files.GERMAN_GIRO)
    assert table.columns[:3] == ["Buchungstag", "Wertstellung", "Begünstigter/Zahlungspflichtiger"]
    assert c.guess_mapping(table.columns) == c.ColumnMapping(
        date="Buchungstag",
        value_date="Wertstellung",
        amount="Betrag (€)",
        counterparty="Begünstigter/Zahlungspflichtiger",
        iban="IBAN",
        purpose=["Verwendungszweck"],
    )
    assert (p.date_format, p.decimal, p.decimal_ambiguous, p.errors) == (
        "dd.mm.yyyy",
        ",",
        False,
        [],
    )
    first = p.rows[0]
    assert first.booking_date == date(2026, 11, 2)
    assert first.value_date == date(2026, 11, 3)
    assert first.amount == Decimal("-1234.56")
    assert first.currency == "EUR"
    assert first.counterparty_name == "Bäckerei Müller"
    assert first.counterparty_iban == "DE00123456780000000001"
    assert first.raw["Verwendungszweck"] == "Brötchen"


def test_english_comma_iso_dates() -> None:
    _, p = parse(files.ENGLISH)
    assert (p.date_format, p.decimal) == ("yyyy-mm-dd", ".")
    assert amounts(p) == [Decimal("-1234.56"), Decimal("2000.00"), Decimal("0.00")]
    assert p.rows[0].counterparty_name == "Example Shop, Ltd."
    assert p.rows[0].purpose == "Order 1 first"  # two purpose columns


def test_tab_debit_credit() -> None:
    table, p = parse(files.DEBIT_CREDIT)
    mapping = c.guess_mapping(table.columns)
    assert (mapping.debit, mapping.credit, mapping.amount) == ("Soll", "Haben", None)
    # debit is negative whether or not the file writes a sign
    assert amounts(p) == [Decimal("-10.00"), Decimal("-5.50"), Decimal("99.00")]
    assert p.errors == []


def test_broker_iso_timestamps() -> None:
    _, p = parse(files.BROKER)
    assert p.errors == []
    assert p.rows[0].booking_date == date(2026, 3, 1)
    assert amounts(p) == [Decimal("-500.00"), Decimal("12.34")]
    assert p.rows[0].counterparty_iban is None


def test_quoted_multiline_and_line_numbers() -> None:
    table, p = parse(files.MULTILINE)
    assert p.rows[0].purpose == "Line one; still one Line two"
    assert [line for line, _ in table.rows] == [2, 5]
    _, p = parse(files.MULTILINE.replace(b"-2,00", b"abc"))
    assert p.errors == [c.RowError(5, "Betrag", "Unreadable amount")]


def test_footer_totals_are_skipped() -> None:
    _, p = parse(files.FOOTER)
    assert (len(p.rows), p.skipped, p.errors) == (2, 2, [])


@pytest.mark.parametrize("delimiter", [";", ",", "\t", "|"])
def test_delimiters_and_bom(delimiter: str) -> None:
    text = delimiter.join(["Datum", "Betrag", "Zweck"]) + "\n"
    text += delimiter.join(["01.02.2026", "5", "x"]) + "\n"
    table, p = parse(text.encode("utf-8-sig"))
    assert table.columns == ["Datum", "Betrag", "Zweck"]
    assert amounts(p) == [Decimal("5.00")]


def test_commas_in_text_do_not_beat_the_real_delimiter() -> None:
    data = table_of("01.02.2026;-1,00;a, b, c\n02.02.2026;-2,00;d, e, f")
    assert c.read(data).columns == ["Datum", "Betrag", "Zweck"]


def test_preamble_with_dates_is_not_the_header() -> None:
    data = (
        b"Zeitraum;01.01.2026;31.01.2026\nStand;31.01.2026;x\nDatum;Betrag;Zweck\n01.01.2026;1;x\n"
    )
    assert c.read(data).columns == ["Datum", "Betrag", "Zweck"]


def test_duplicate_and_empty_column_names() -> None:
    data = table_of("01.02.2026;1;2;x", "Datum;Betrag;Betrag;")
    assert c.read(data).columns == ["Datum", "Betrag", "Betrag (2)", "Column 4"]


@pytest.mark.parametrize(
    "data,message",
    [
        (b"", "No header"),
        (b"just some text\nmore text\n", "No header"),
        (b"Datum;Betrag;Zweck\n", "No header"),
        (b"\x81\x8d\x8f", "cannot be read"),
        ("Datum;Betrag;Zweck\n01.01.2026;1;x\n".encode("utf-16"), "cannot be read"),
        (b'Datum;Betrag;Zweck\n01.01.2026;1;"open\n02.01.2026;2;y\n', "cannot be read"),
        (b"x" * (5 * 1024 * 1024 + 1), "5 MB"),
    ],
)
def test_unreadable_files(data: bytes, message: str) -> None:
    with pytest.raises(c.CsvError, match=message):
        c.read(data)


def test_row_limit() -> None:
    row = "01.01.2026;1;x\n"
    assert len(c.read(("Datum;Betrag;Zweck\n" + row * c.MAX_ROWS).encode()).rows) == c.MAX_ROWS
    with pytest.raises(c.CsvError, match="50,000"):
        c.read(("Datum;Betrag;Zweck\n" + row * (c.MAX_ROWS + 1)).encode())


@pytest.mark.parametrize(
    "text,expected",
    [
        ("1.234,56", "1234.56"),
        ("12,5-", "-12.50"),
        ("+12,50", "12.50"),
        ("12,50+", "12.50"),
        ("-12,50 €", "-12.50"),
        ("€ 1\u00a0234,00", "1234.00"),
        ("1\u202f234,00", "1234.00"),
        ("\u22127,00", "-7.00"),
        ("1\u2009000", "1000.00"),
    ],
)
def test_german_amounts(text: str, expected: str) -> None:
    _, p = parse(table_of(f"01.02.2026;{text};x"), decimal=",")
    assert (p.errors, amounts(p)) == ([], [Decimal(expected)])


@pytest.mark.parametrize(
    "value,message",
    [
        ("1,234", "More than two decimals"),
        ("abc", "Unreadable amount"),
        ("-5-", "Unreadable amount"),
        ("1.23,00", "Unreadable amount"),
        ("1000000000000,00", "Amount too large"),
        ("9" * 40, "Amount too large"),
        ("", "Missing amount"),
    ],
)
def test_bad_amounts(value: str, message: str) -> None:
    _, p = parse(table_of(f"01.02.2026;{value};x"), decimal=",")
    assert p.errors == [c.RowError(2, "Betrag", message)]


@pytest.mark.parametrize(
    "values,decimal,ambiguous",
    [
        (["1.234"], None, True),
        (["1,234", "5"], None, True),
        (["1.234", "1,50"], ",", False),
        (["1,234", "1.50"], ".", False),
        (["1.234.567"], ",", False),
        (["5", "-7"], ",", False),
    ],
)
def test_decimal_guess(values: list[str], decimal: str | None, ambiguous: bool) -> None:
    rows = "\n".join(f"01.02.2026;{v};x" for v in values)
    _, p = parse(table_of(rows))
    assert (p.decimal, p.decimal_ambiguous) == (decimal, ambiguous)
    if ambiguous:
        assert (p.rows, p.errors, p.total) == ([], [], len(values))


def test_ambiguity_resolved_by_choice() -> None:
    _, p = parse(table_of("01.02.2026;1.234;x"), decimal=",")
    assert amounts(p) == [Decimal("1234.00")]


@pytest.mark.parametrize(
    "value,fmt",
    [
        ("5.2.2026", "dd.mm.yyyy"),
        ("05.02.26", "dd.mm.yy"),
        ("2026-02-05", "yyyy-mm-dd"),
        ("2026-02-05 13:00:00", "yyyy-mm-dd"),
        ("05/02/2026", "dd/mm/yyyy"),
    ],
)
def test_date_formats(value: str, fmt: str) -> None:
    _, p = parse(table_of(f"{value};1;x"))
    assert (p.date_format, p.rows[0].booking_date) == (fmt, date(2026, 2, 5))


@pytest.mark.parametrize(
    "value,message",
    [
        ("31.02.2026", "Unreadable date"),
        ("2026-02-05", "Unreadable date"),  # one format per file
        ("31.12.1969", "Date out of range"),
        ("01.01.2099", "Date out of range"),
        ("", "Missing date"),
    ],
)
def test_bad_dates(value: str, message: str) -> None:
    _, p = parse(table_of(f"01.02.2026;1;x\n02.02.2026;1;x\n{value};1;x\n03.02.2026;1;x"))
    assert p.errors == [c.RowError(4, "Datum", message)]


def test_bad_value_date_currency_cells_and_both_sides() -> None:
    data = table_of(
        "01.02.2026;x;1;EUR;a\n01.02.2026;;1;USD;a", "Datum;Valuta;Betrag;Währung;Zweck"
    )
    _, p = parse(data)
    assert p.errors == [
        c.RowError(2, "Valuta", "Unreadable date"),
        c.RowError(3, "Währung", "Currency differs from the account"),
    ]
    _, p = parse(data.replace(b";x;", b";;"), currency=None)  # no account yet
    assert p.errors == []
    _, p = parse(table_of("01.02.2026;1;2", "Datum;Soll;Haben"))
    assert p.errors == [c.RowError(2, "Haben", "Both debit and credit are filled")]
    _, p = parse(table_of("01.02.2026;0,00;2,00", "Datum;Soll;Haben"))
    assert amounts(p) == [Decimal("2.00")]


def test_too_many_cells() -> None:
    _, p = parse(table_of("01.02.2026;1;x\n01.02.2026;1;x;y\n01.02.2026;1;x;;"))
    assert p.errors == [c.RowError(3, None, "Too many cells")]


def test_long_values_and_implausible_iban() -> None:
    header = "Datum;Betrag;Empfänger;IBAN"
    _, p = parse(table_of(f"01.02.2026;1;{'n' * 300};not an iban " + "1" * 60, header))
    assert p.rows[0].counterparty_name == "n" * 255
    assert p.rows[0].counterparty_iban is None
    _, p = parse(table_of("01.02.2026;1;a;de00 1234 5678 0000 0000 01", header))
    assert p.rows[0].counterparty_iban == "DE00123456780000000001"


def test_incomplete_mapping_parses_nothing() -> None:
    table = c.read(table_of("01.02.2026;1;x", "A;B;C"))
    p = c.parse(table, c.guess_mapping(table.columns), TODAY, "EUR")
    assert (p.rows, p.errors, p.total) == ([], [], 0)


def test_mapping_with_unknown_column() -> None:
    table = c.read(table_of("01.02.2026;1;x"))
    with pytest.raises(c.CsvError, match="column"):
        c.parse(table, c.ColumnMapping(date="Datum", amount="nope"), TODAY, "EUR")


HEAD = "Datum;Betrag;Zweck;IBAN"


@pytest.mark.parametrize(
    "header,first,second",
    [
        (HEAD, "01.02.2026;1;a;x;", "02.02.2026;2;b;y;"),  # data ends in a delimiter
        (HEAD + ";", "01.02.2026;1;a;x", "02.02.2026;2;b;y"),  # header does
        (HEAD, "01.02.2026;1;a;", "02.02.2026;2;b;y"),  # first row merely has no IBAN
        (HEAD, "01.02.2026;1;a;;", "02.02.2026;2;b;y;"),  # both
        (HEAD + ";;", "01.02.2026;1;;", "02.02.2026;2;b;y"),
    ],
)
def test_trailing_empty_cells(header: str, first: str, second: str) -> None:
    table, p = parse(table_of(f"{first}\n{second}", header))
    assert table.columns[:4] == ["Datum", "Betrag", "Zweck", "IBAN"]
    assert (p.errors, amounts(p)) == ([], [Decimal("1.00"), Decimal("2.00")])


def test_trailing_delimiters_do_not_change_the_delimiter() -> None:
    data = table_of("01.02.2026;-1,00;a, b, c;\n02.02.2026;-2,00;d, e, f;")
    assert c.read(data).columns == ["Datum", "Betrag", "Zweck"]


def test_short_preamble_line_with_a_date_is_no_header() -> None:
    data = b"Konto;Giro;privat\nStand:;01.01.2026\nDatum;Betrag;Zweck\n01.01.2026;1;x\n"
    assert c.read(data).columns == ["Datum", "Betrag", "Zweck"]


@pytest.mark.parametrize(
    "value,expected",
    [
        ("12,00 EUR", "12.00"),
        ("EUR -12,00", "-12.00"),
        ("-12,00 EUR", "-12.00"),
        ("-EUR 12,00", "-12.00"),
        ("12,00- EUR", "-12.00"),
        ("1.234 EUR", "1234.00"),
    ],
)
def test_amounts_with_currency_code(value: str, expected: str) -> None:
    _, p = parse(table_of(f"01.02.2026;{value};x\n01.02.2026;1,50 EUR;x"))
    assert (p.errors, p.decimal) == ([], ",")
    assert p.rows[0].amount == Decimal(expected)
    assert p.rows[0].currency == "EUR"


def test_currency_code_must_match() -> None:
    wrong = c.RowError(2, "Betrag", "Currency differs from the account")
    _, p = parse(table_of("01.02.2026;12,00 USD;x"))
    assert p.errors == [wrong]
    _, p = parse(table_of("01.02.2026;12,00 USD;x"), currency=None)  # no account yet
    assert (p.errors, p.rows[0].currency) == ([], "USD")
    data = table_of("01.02.2026;12,00 USD;EUR", "Datum;Betrag;Währung")
    assert parse(data, currency=None)[1].errors == [wrong]
    _, p = parse(table_of("01.02.2026;EUR EUR 1;x"))
    assert p.errors == [c.RowError(2, "Betrag", "Unreadable amount")]


def test_currency_code_decides_ambiguity_like_a_bare_number() -> None:
    _, p = parse(table_of("01.02.2026;EUR 1.234;x"))
    assert p.decimal_ambiguous


@pytest.mark.parametrize("closing", ["Summe;;3,00", "Summe;Total;3,00", ";;3,00"])
def test_closing_lines_without_a_digit_in_the_date_cell(closing: str) -> None:
    header = "Zweck;Datum;Betrag"
    rows = f"a;01.02.2026;1,00\nb;02.02.2026;2,00\n{closing}\n{closing}"
    _, p = parse(table_of(rows, header))
    assert (len(p.rows), p.total, p.skipped, p.errors) == (2, 2, 2, [])


@pytest.mark.parametrize(
    "rows,message",
    [
        # in the middle of the file
        ("01.02.2026;1;a\n;3;x\n02.02.2026;2;b", "Missing date"),
        ("01.02.2026;1;a\nSumme;3;x\n02.02.2026;2;b", "Unreadable date"),
        # at the end, but the date cell has a digit
        ("01.02.2026;1;a\n31.02.2026;3;x", "Unreadable date"),
    ],
)
def test_amount_without_date_is_still_an_error(rows: str, message: str) -> None:
    _, p = parse(table_of(rows))
    assert p.errors == [c.RowError(3, "Datum", message)]


def test_no_footers_without_any_readable_date() -> None:
    # e.g. a text column mapped as date: must not skip everything silently
    table = c.read(table_of("01.02.2026;1;a\n02.02.2026;1;b"))
    mapping = c.ColumnMapping(date="Zweck", amount="Betrag")
    p = c.parse(table, mapping, TODAY, "EUR")
    assert (p.skipped, len(p.errors)) == (0, 2)


def _filled(head: str, line: str, tail: str = "") -> bytes:
    """head, then `line` repeated up to the size limit."""
    n = (c.MAX_BYTES - len(head) - len(tail)) // len(line)
    return (head + line * n + tail).encode()


_HALF = c.MAX_BYTES // 2
_WIDE = ";".join(f"{'n' * 60}{i}" for i in range(c.MAX_COLUMNS))
_FULL_ROW = "01.01.2026;1" + ";x" * (c.MAX_COLUMNS - 2) + "\n"
_LONG = "1." * 65_000

WORST = {
    "padded header, short rows": _filled(
        "a;b;c" + ";" * _HALF + "\n01.01.2026;1;x\n", "01.01.2026;1\n"
    ),
    # scored row by row against the header, within the row limit
    "padded header, most rows allowed": _filled(
        "a;b;c" + ";" * _HALF + "\n", f"01.01.2026;1;{'x' * 40}\n"
    ),
    "wide header, short rows": _filled(
        "a;" * (_HALF // 4) + "\n01.01.2026" + ";x" * (_HALF // 4) + "\n", "1;1\n"
    ),
    "preamble without a header": _filled("", "a;b;c\n"),
    "nothing but delimiters": _filled("", ";,\t|"),
    "delimiter lines": _filled("", ";;;,,,\t|\n"),
    "blank lines": _filled("", "\n"),
    "most columns, full rows": _filled(_WIDE + "\n", _FULL_ROW),
    "most columns, shortest rows": _filled(
        _WIDE + "\n01.01.2026;1" + ";" * (c.MAX_COLUMNS - 2) + "\n", "1;1\n"
    ),
    "long cells": _filled("Datum;Betrag;Zweck\n01.01.2026;1;x\n", f"{_LONG};{_LONG};{_LONG}x\n"),
}


@pytest.mark.parametrize("name", WORST)
def test_worst_shapes_finish_quickly(name: str) -> None:
    started = time.perf_counter()
    try:
        table = c.read(WORST[name])
        mapping = c.ColumnMapping(date=table.columns[0], amount=table.columns[1])
        mapping.purpose = table.columns * 1000  # the list comes from the request
        c.guess_mapping(table.columns)
        c.parse(table, mapping, TODAY, "EUR")
    except c.CsvError:
        pass
    assert time.perf_counter() - started < 5


def test_column_limit_and_long_names() -> None:
    def file(columns: int) -> bytes:
        names = ";".join("n" * 100 for _ in range(columns))
        return f"{names}\n01.01.2026;1{';x' * (columns - 2)}\n".encode()

    names = c.read(file(c.MAX_COLUMNS)).columns
    assert len(set(names)) == c.MAX_COLUMNS
    assert max(map(len, names)) <= 70
    with pytest.raises(c.CsvError, match="columns"):
        c.read(file(c.MAX_COLUMNS + 1))


def test_row_limit_stops_reading() -> None:
    with pytest.raises(c.CsvError, match="50,000"):
        c.read(_filled("Datum;Betrag;Zweck\n", "01.01.2026;1\n"))
