"""camt, MT940 and OFX through the import API; docs/specs/2026-12-22-m10-import-formats.md."""

import logging
import time
from collections.abc import Callable
from datetime import date
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from ebbflow import statement_import
from ebbflow.csv_import import MAX_BYTES
from ebbflow.models.banking import Account, BalanceSnapshot, Connection, Transaction
from tests import statement_files as sf
from tests.api.test_imports import ACCOUNT, SIMPLE, b64, count, preview, run

TODAY = date(2026, 12, 22)
FILES: dict[str, Callable[..., bytes]] = {
    "camt": lambda **kw: sf.camt(sf.camt_statement(**kw)),
    "mt940": lambda **kw: sf.mt940(sf.mt940_statement(**kw)),
    "ofx": sf.ofx,
    "ofx2": lambda **kw: sf.ofx(xml=True, **kw),
}


def make(kind: str, txs: list[sf.Tx] = sf.TXS, iban: str = sf.IBAN, **kw: Any) -> bytes:
    name = "iban" if kind == "camt" else "account"
    return FILES[kind](txs=txs, **{name: iban}, **kw)


def upload(client: TestClient, data: bytes, **extra: Any) -> httpx.Response:
    body = {"content": b64(data), **extra}
    if "connection_id" not in extra:
        body.setdefault("account", ACCOUNT)
    r: httpx.Response = client.post("/api/imports", json=body)
    return r


def message(r: httpx.Response) -> str:
    detail = r.json()["detail"]
    return str(detail if isinstance(detail, str) else detail[0]["msg"])


def refused(client: TestClient, data: bytes, expected: str, **extra: Any) -> None:
    """Preview and import answer 422 with the same message, and nothing is stored."""
    for r in (preview(client, data), upload(client, data, **extra)):
        assert r.status_code == 422, r.text
        assert expected in message(r), r.text
        assert len(r.text) < 500


@pytest.mark.parametrize("kind", FILES)
def test_import_with_balance_and_iban(client: TestClient, db_session: Session, kind: str) -> None:
    fmt = kind.rstrip("2")
    seen = preview(client, make(kind)).json()
    assert (seen["format"], seen["currency"], seen["balance"], seen["balance_date"]) == (
        fmt,
        "EUR",
        "1500.00",
        "2026-06-30",
    )
    assert (seen["columns"], seen["mapping"], seen["date_format"], seen["decimal"]) == (
        [],
        None,
        None,
        None,
    )
    assert (seen["total"], seen["skipped"], seen["errors"]) == (2, 0, [])
    first = seen["rows"][0]
    assert (first["booking_date"], first["amount"], first["currency"]) == (
        "2026-06-01",
        "-12.34",
        "EUR",
    )
    assert (first["counterparty_name"], first["purpose"]) == ("Demo Shop", "Order 1")
    assert count(db_session, Connection) == 0

    r = upload(client, make(kind))
    assert r.status_code == 200, r.text
    assert (r.json()["new"], r.json()["duplicates"]) == (2, 0)
    account = db_session.scalars(select(Account)).one()
    assert account.iban == sf.IBAN
    snap = db_session.scalars(select(BalanceSnapshot)).one()
    assert (str(snap.balance), str(snap.date)) == ("1500.00", "2026-06-30")
    assert db_session.scalars(select(Connection.fields)).one() == {"format": fmt}

    again = upload(client, make(kind), connection_id=r.json()["connection_id"])
    assert (again.json()["new"], again.json()["duplicates"]) == (0, 2)


@pytest.mark.parametrize("kind", FILES)
def test_overlapping_files(client: TestClient, db_session: Session, kind: str) -> None:
    coffee: sf.Tx = (2, "-2.00", "Demo Cafe", "coffee")
    first = upload(client, make(kind, [sf.TXS[0], coffee])).json()
    later = make(kind, [coffee, (3, "-3.00", "Demo Shop", "c")])
    second = upload(client, later, connection_id=first["connection_id"]).json()
    # OFX tells them apart by FITID, which the builder derives from the position
    expected = (2, 0) if kind.startswith("ofx") else (1, 1)
    assert (second["new"], second["duplicates"]) == expected


def test_ofx_fitid_decides(client: TestClient) -> None:
    first = upload(client, sf.ofx()).json()
    reworded = [(d, a, n, f"{p} (booked)") for d, a, n, p in sf.TXS]
    r = upload(client, sf.ofx(txs=reworded), connection_id=first["connection_id"])
    assert (r.json()["new"], r.json()["duplicates"]) == (0, 2)


@pytest.mark.parametrize(
    "data",
    [
        sf.camt(
            sf.camt_statement([sf.TXS[0]], balance="1.00", balance_day=1),
            sf.camt_statement([sf.TXS[1]], balance="-2.00", balance_day=2),
        ),
        sf.mt940(
            sf.mt940_statement([sf.TXS[0]], balance="1.00", balance_day=1),
            sf.mt940_statement([sf.TXS[1]], balance="-2.00", balance_day=2),
        ),
    ],
    ids=["camt", "mt940"],
)
def test_two_statements_of_one_account(client: TestClient, data: bytes) -> None:
    seen = preview(client, data).json()
    assert (seen["total"], seen["balance"], seen["balance_date"]) == (2, "-2.00", "2026-06-02")


@pytest.mark.parametrize(
    "data",
    [
        sf.camt(sf.camt_statement(), sf.camt_statement(iban=sf.OTHER_IBAN)),
        sf.mt940(sf.mt940_statement(), sf.mt940_statement(account=sf.OTHER_IBAN)),
        sf.mt940(
            sf.mt940_statement(account="12030000/1111"),
            sf.mt940_statement(account="12030000/2222"),
        ),
        sf.ofx().replace(
            b"</STMTTRNRS>",
            b"</STMTTRNRS><STMTTRNRS><STMTRS><BANKACCTFROM><ACCTID>999</BANKACCTFROM>"
            b"</STMTRS></STMTTRNRS>",
        ),
    ],
    ids=["camt", "mt940", "mt940-numbers", "ofx"],
)
def test_several_accounts_refused(client: TestClient, db_session: Session, data: bytes) -> None:
    refused(client, data, "several accounts")
    assert count(db_session, Connection) == 0


@pytest.mark.parametrize("kind", FILES)
def test_other_iban_409(client: TestClient, db_session: Session, kind: str) -> None:
    cid = upload(client, make(kind)).json()["connection_id"]
    other = make(kind, [(3, "-3.00", "Demo Shop", "c")], iban=sf.OTHER_IBAN)
    for r in (preview(client, other, connection_id=cid), upload(client, other, connection_id=cid)):
        assert r.status_code == 409
        assert message(r) == "The file belongs to another IBAN than the account"
    assert count(db_session, Transaction) == 2


@pytest.mark.parametrize("account", ["12030000/1234567", "DE00000000000000000001"])
def test_only_real_ibans_are_stored(client: TestClient, db_session: Session, account: str) -> None:
    assert upload(client, sf.mt940(sf.mt940_statement(account=account))).status_code == 200
    assert db_session.scalars(select(Account)).one().iban is None


def test_other_format_409_in_both_directions(client: TestClient, db_session: Session) -> None:
    csv_id = run(client, SIMPLE).json()["connection_id"]
    r = upload(client, sf.ofx(), connection_id=csv_id)
    assert (r.status_code, message(r)) == (409, "This account imports CSV files, this file is OFX")
    assert preview(client, sf.ofx(), connection_id=csv_id).status_code == 409

    camt_id = upload(client, sf.camt()).json()["connection_id"]
    assert preview(client, SIMPLE, connection_id=camt_id).status_code == 409
    mapping = {"date": "Datum", "amount": "Betrag"}
    for data, extra in (
        (SIMPLE, {"mapping": mapping, "date_format": "dd.mm.yyyy", "decimal": ","}),
        (sf.mt940(), {}),
    ):
        assert upload(client, data, connection_id=camt_id, **extra).status_code == 409
    assert count(db_session, Transaction) == 4


@pytest.mark.parametrize("missing", ["mapping", "date_format", "decimal"])
def test_csv_needs_the_mapping_fields(client: TestClient, missing: str) -> None:
    extra = {
        "mapping": {"date": "Datum", "amount": "Betrag"},
        "date_format": "dd.mm.yyyy",
        "decimal": ",",
    }
    del extra[missing]
    r = upload(client, SIMPLE, **extra)
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["body", missing]


def test_client_balance_wins(client: TestClient, db_session: Session) -> None:
    upload(client, sf.camt(), balance="7.00", balance_date="2026-07-01")
    snap = db_session.scalars(select(BalanceSnapshot)).one()
    assert (str(snap.balance), str(snap.date)) == ("7.00", "2026-07-01")


def test_without_balance(client: TestClient, db_session: Session) -> None:
    assert preview(client, sf.ofx(balance=None)).json()["balance"] is None
    assert upload(client, sf.ofx(balance=None)).status_code == 200
    assert count(db_session, BalanceSnapshot) == 0


@pytest.mark.parametrize("kind", FILES)
def test_currency_must_match(client: TestClient, kind: str) -> None:
    usd = make(kind, currency="USD")
    r = upload(client, usd)
    assert (r.status_code, message(r)) == (
        422,
        "The file is in another currency than the account",
    )
    assert upload(client, usd, account={**ACCOUNT, "currency": "USD"}).status_code == 200


def test_file_without_currency_takes_the_accounts(client: TestClient, db_session: Session) -> None:
    data = sf.ofx(currency=None)
    assert preview(client, data).json()["currency"] is None
    r = upload(client, data, account={**ACCOUNT, "currency": "CHF"})
    assert r.status_code == 200
    assert set(db_session.scalars(select(Transaction.currency))) == {"CHF"}
    seen = preview(client, data, connection_id=r.json()["connection_id"]).json()
    assert seen["rows"][0]["currency"] == "CHF"


@pytest.mark.parametrize(
    "data",
    [
        sf.camt(sf.camt_statement(extra=sf.camt_entry(3, "-1.00", "a", "b", currency="USD"))),
        sf.ofx().replace(b"<FITID>", b"<CURRENCY><CURRATE>1.1<CURSYM>USD</CURRENCY><FITID>"),
    ],
    ids=["camt", "ofx"],
)
def test_entry_in_another_currency(client: TestClient, data: bytes) -> None:
    refused(client, data, "several currencies")


def test_pending_is_skipped(client: TestClient) -> None:
    pending = sf.camt_entry(3, "-5.00", "a", "b", status="PDNG")
    ofx_pending = sf.ofx().replace(
        b"</BANKTRANLIST>",
        b"</BANKTRANLIST><BANKTRANLISTP><STMTTRNP><TRNAMT>-5.00</STMTTRNP></BANKTRANLISTP>",
    )
    for data in (sf.camt(sf.camt_statement(extra=pending)), ofx_pending):
        seen = preview(client, data).json()
        assert (seen["total"], seen["skipped"]) == (2, 1)
    r = upload(client, sf.camt(sf.camt_statement(extra=pending))).json()
    assert (r["new"], r["skipped"]) == (2, 1)


def test_batch_entry_stays_one_row(client: TestClient) -> None:
    batch = sf.camt_entry(3, "-30.00", "a", "b").replace(
        "</TxDtls>", "</TxDtls><TxDtls><RmtInf><Ustrd>second</Ustrd></RmtInf></TxDtls>"
    )
    assert preview(client, sf.camt(sf.camt_statement(extra=batch))).json()["total"] == 3


def test_mt940_reversal_of_a_credit_is_negative(client: TestClient) -> None:
    data = sf.mt940().replace(b"C2000,00", b"RC2000,00")
    assert preview(client, data).json()["rows"][1]["amount"] == "-2000.00"


@pytest.mark.parametrize(
    "data",
    [
        sf.camt(sf.camt_statement([(1, "-1.00", "Bäcker", "Brötchen")]), encoding="ISO-8859-1"),
        sf.camt(sf.camt_statement([(1, "-1.00", "Bäcker", "Brötchen")]), encoding="UTF-16"),
        sf.mt940(sf.mt940_statement([(1, "-1.00", "Bäcker", "Brötchen")]), encoding="cp1252"),
        sf.mt940(sf.mt940_statement([(1, "-1.00", "Bäcker", "Brötchen")]), encoding="utf-8-sig"),
        sf.ofx([(1, "-1.00", "Bäcker", "Brötchen")], encoding="cp1252"),
        sf.ofx([(1, "-1.00", "Bäcker", "Brötchen")], encoding="utf-8"),
        sf.ofx([(1, "-1,00", "Bäcker", "Brötchen")], xml=True),
    ],
    ids=[
        "camt-latin1",
        "camt-utf16",
        "mt940-cp1252",
        "mt940-bom",
        "ofx-cp1252",
        "ofx-utf8",
        "ofx2",
    ],
)
def test_encodings(client: TestClient, data: bytes) -> None:
    [row] = preview(client, data).json()["rows"]
    assert (row["amount"], row["counterparty_name"], row["purpose"]) == (
        "-1.00",
        "Bäcker",
        "Brötchen",
    )


def test_long_texts_are_cut(client: TestClient, db_session: Session) -> None:
    data = sf.ofx([(1, "-1.00", "n" * 1000, "&amp;" * 1000)], account="x" * 1000)
    assert upload(client, data).status_code == 200
    tx = db_session.scalars(select(Transaction)).one()
    assert (tx.counterparty_name, tx.purpose) == ("n" * 255, "&" * 1000)


CAMT = sf.camt()
MT940 = sf.mt940()
OFX = sf.ofx()
OFX2 = sf.ofx(xml=True)


def _camt(old: bytes, new: bytes) -> bytes:
    return CAMT.replace(old, new, 1)


BOMB = (
    b'<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;">]>'
    b"<Document><BkToCstmrStmt><Stmt>&b;</Stmt></BkToCstmrStmt></Document>"
)
XXE = (
    b'<?xml version="1.0"?><!DOCTYPE d [<!ENTITY x SYSTEM "file:///etc/hosts">]>'
    b"<Document>&x;</Document>"
)

HOSTILE: dict[str, tuple[bytes, str]] = {
    "camt-truncated": (CAMT[: len(CAMT) // 2], "cannot be read as camt"),
    "camt-bomb": (BOMB, "cannot be read as camt"),
    "camt-xxe": (XXE, "cannot be read as camt"),
    "camt-deep": (b"<a>" * 200_000 + b"</a>" * 200_000, "No camt"),
    "camt-encoding": (b'<?xml version="1.0" encoding="nope"?><a/>', "cannot be read as camt"),
    "camt-other-xml": (b"<html><body/></html>", "No camt"),
    "camt-nan": (_camt(b">12.34<", b">NaN<"), "Transaction 1: unreadable amount"),
    "camt-infinity": (_camt(b">12.34<", b">Infinity<"), "Transaction 1: unreadable amount"),
    "camt-exponent": (_camt(b">12.34<", b">1e999999<"), "Transaction 1: unreadable amount"),
    "camt-huge": (_camt(b">12.34<", b">" + b"9" * 20 + b"<"), "amount too large"),
    "camt-decimals": (_camt(b">12.34<", b">12.345<"), "more than two decimals"),
    "camt-no-amount": (_camt(b'<Amt Ccy="EUR">12.34</Amt>', b""), "Transaction 1: missing amount"),
    "camt-no-booking-date": (
        _camt(b"<BookgDt><Dt>2026-06-01</Dt></BookgDt>", b""),
        "Transaction 1: missing date",
    ),
    "camt-bad-date": (_camt(b"<Dt>2026-06-01</Dt></BookgDt>", b"<Dt>x</Dt></BookgDt>"), "date"),
    "camt-old-date": (
        _camt(b"<Dt>2026-06-01</Dt></BookgDt>", b"<Dt>1900-01-01</Dt></BookgDt>"),
        "date out of range",
    ),
    "camt-no-side": (_camt(b"<CdtDbtInd>DBIT</CdtDbtInd>", b""), "Transaction 1"),
    "camt-nested": (_camt(b"<NtryDtls>", b"<NtryDtls><Ntry/>"), "cannot be read as camt"),
    "camt-balance": (_camt(b">1500.00<", b">x<"), "Balance: unreadable amount"),
    "camt-future-balance": (
        sf.camt(sf.camt_statement().replace("2026-06-30", "2099-01-01")),
        "Balance date out of range",
    ),
    "camt-currency": (
        sf.camt(sf.camt_statement(currency="EURO")),
        "Unreadable currency",
    ),
    "mt940-truncated": (MT940[: len(MT940) // 2], ""),
    "mt940-no-closing": (MT940.split(b":62F:")[0], "incomplete"),
    "mt940-bad-line": (MT940.replace(b":61:260601", b":61:xx0601"), "cannot be read as MT940"),
    "mt940-bad-date": (MT940.replace(b":61:260601", b":61:261341"), "cannot be read as MT940"),
    "mt940-amount": (MT940.replace(b"12,34", b"1,234"), "more than two decimals"),
    "mt940-nan": (MT940.replace(b"12,34", b"NaN"), "cannot be read as MT940"),
    "mt940-commas": (MT940.replace(b"12,34", b",,,"), "cannot be read as MT940"),
    "mt940-old-date": (MT940.replace(b":61:260601", b":61:690601"), ""),
    "mt940-nul": (MT940.replace(b"Demo", b"De\x00o"), "cannot be read as MT940"),
    "mt940-stray": (b":61:2606010601D1,00NMSCNONREF\n" + MT940, "cannot be read as MT940"),
    "mt940-many-details": (
        MT940.replace(b":62F:", (b":86:" + b"x" * 500 + b"\n") * 20 + b":62F:"),
        "cannot be read as MT940",
    ),
    "mt940-only-header": (b":20:X\n", "incomplete"),
    "ofx-truncated": (OFX[: len(OFX) // 2], "incomplete"),
    "ofx2-truncated": (OFX2[: len(OFX2) // 2], "cannot be read as OFX"),
    "ofx-unclosed-transaction": (OFX.replace(b"</STMTTRN>", b"", 1), "incomplete"),
    "ofx-unopened-transaction": (OFX.replace(b"<STMTTRN>", b"", 1), "incomplete"),
    "ofx-nan": (OFX.replace(b"-12.34", b"NaN"), "Transaction 1: unreadable amount"),
    "ofx-infinity": (OFX.replace(b"-12.34", b"-Infinity"), "Transaction 1: unreadable amount"),
    "ofx-decimals": (OFX.replace(b"-12.34", b"-12.345"), "more than two decimals"),
    "ofx-no-amount": (OFX.replace(b"<TRNAMT>-12.34\n", b""), "Transaction 1: missing amount"),
    "ofx-no-date": (OFX.replace(b"<DTPOSTED>20260601", b"<DTPOSTED>"), "unreadable date"),
    "ofx-bad-date": (OFX.replace(b"20260601", b"20261341"), "Transaction 1: unreadable date"),
    "ofx-year-0": (OFX.replace(b"20260601", b"00000101"), "Transaction 1: unreadable date"),
    "ofx-nul": (OFX.replace(b"Demo Shop", b"De\x00o"), "cannot be read as OFX"),
    "ofx-doctype": (
        OFX2.replace(b"<OFX>", b'<!DOCTYPE OFX [<!ENTITY a "a">]><OFX>'),
        "cannot be read as OFX",
    ),
    "ofx-investment": (b"OFXHEADER:100\n<OFX><INVSTMTRS></INVSTMTRS></OFX>", "Investment"),
    "ofx-empty": (b"OFXHEADER:100\n<OFX></OFX>", "No bank statement"),
    "ofx-no-body": (b"OFXHEADER:100\n", "No bank statement"),
    "too-large": (b"OFXHEADER:100\n" + b" " * MAX_BYTES, "5 MB"),
}


@pytest.mark.parametrize("name", HOSTILE)
def test_hostile_files_422(client: TestClient, db_session: Session, name: str) -> None:
    data, expected = HOSTILE[name]
    if name == "too-large":  # longer than the content field allows
        data = data[: MAX_BYTES + 1]
    refused(client, data, expected)
    assert count(db_session, Connection) == 0


def test_nothing_of_the_file_is_logged(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    data = sf.mt940().replace(b":61:260601", b":61:secret")
    assert preview(client, data).status_code == 422
    assert "secret" not in caplog.text and "Demo" not in caplog.text


def _fill(head: bytes, unit: Callable[[int], bytes], tail: bytes) -> bytes:
    size = len(head) + len(tail)
    parts = []
    i = 0
    while size + len(part := unit(i)) <= MAX_BYTES:
        parts.append(part)
        size += len(part)
        i += 1
    return head + b"".join(parts) + tail


def _appending(head: bytes, tail: bytes, start: bytes) -> tuple[str, bytes]:
    """Detail tags behind something that looks like, but is not, the next transaction."""
    return "mt940", _fill(head, lambda i: start + b":86:\n" * 30, b":62F:" + tail)


def _large() -> dict[str, tuple[str, bytes]]:
    entry = sf.camt_entry(1, "-1.00", "Demo Shop", "p" * 100).encode()
    head, tail = sf.camt(sf.camt_statement([])).split(b"</Stmt>")
    mt_head, mt_tail = sf.mt940(sf.mt940_statement([])).split(b":62F:")
    ofx_head, ofx_tail = sf.ofx([]).split(b"</BANKTRANLIST>")
    tx = ofx_one = sf.ofx([sf.TXS[0]]).split(b"<BANKTRANLIST>\n")[1].split(b"</BANKTRANLIST>")[0]
    tx = ofx_one.replace(b"Order 1", b"p" * 100)
    booking = b":61:2606010601D1,00NMSCNONREF\n"
    return {
        "mt940-append-20c": _appending(mt_head + booking, mt_tail, b":20C:x\n"),
        "mt940-append-newline-20": _appending(mt_head + booking, mt_tail, b":\n20:x\n"),
        "mt940-append-61-without-type": _appending(mt_head, mt_tail, b":61:2606010601D1,00\n"),
        "camt": ("camt", _fill(head, lambda i: entry, b"</Stmt>" + tail)),
        "mt940": (
            "mt940",
            _fill(
                mt_head,
                lambda i: b":61:2606010601D1,00NMSCNONREF\r\n:86:166?00x?20" + b"p" * 60 + b"\r\n",
                b":62F:" + mt_tail,
            ),
        ),
        "ofx": ("ofx", _fill(ofx_head, lambda i: tx, b"</BANKTRANLIST>" + ofx_tail)),
        # shapes that would be quadratic if read carelessly
        "camt-namespace": (
            "camt",
            _fill(b'<a xmlns="' + b"n" * 1_000_000 + b'">', lambda i: b"<b/>", b"</a>"),
        ),
        "camt-attributes": (
            "camt",
            _fill(b"<a ", lambda i: b'x%d="" ' % i, b"/>"),
        ),
        "mt940-continuations": ("mt940", _fill(mt_head, lambda i: b"x\n", b":62F:" + mt_tail)),
        "mt940-statements": ("mt940", _fill(b"", lambda i: b":20:x\n:62F:C260601EUR1,00\n", b"")),
        "ofx-deep": ("ofx", _fill(b"OFXHEADER:100\n<OFX>", lambda i: b"<a>", b"</OFX>")),
        "ofx-brackets": ("ofx", _fill(b"OFXHEADER:100\n<OFX>", lambda i: b"<aaaaaaaa", b"")),
        "ofx-unmatched": (
            "ofx",
            _fill(b"OFXHEADER:100\n<OFX>" + b"<a>" * 500_000, lambda i: b"</b>", b"</OFX>"),
        ),
    }


@pytest.mark.parametrize("name", _large())
def test_5mb_is_read_in_seconds(name: str) -> None:
    fmt, data = _large()[name]
    assert MAX_BYTES - 1000 < len(data) <= MAX_BYTES
    assert statement_import.detect(data) == fmt
    started = time.monotonic()
    try:
        statement = statement_import.read(data, fmt, TODAY)
        assert not name.startswith("mt940-append")
        assert name not in ("camt", "mt940", "ofx") or len(statement.rows) > 5000
    except statement_import.StatementError:
        assert name not in ("camt", "mt940", "ofx")
    seconds = time.monotonic() - started
    print(name, f"{seconds:.2f}s")
    assert seconds < 10
