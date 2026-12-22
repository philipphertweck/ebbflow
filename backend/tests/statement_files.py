"""Synthetic camt, MT940 and OFX statements: invented names, published example IBANs.

A transaction is (day of June 2026, signed amount, name, purpose).
"""

from decimal import Decimal

IBAN = "DE89370400440532013000"
OTHER_IBAN = "DE02120300000000202051"

Tx = tuple[int, str, str, str]
TXS: list[Tx] = [(1, "-12.34", "Demo Shop", "Order 1"), (2, "2000.00", "Demo Employer", "Salary")]


def _side(amount: str) -> str:
    return "DBIT" if amount.startswith("-") else "CRDT"


def camt_entry(
    day: int, amount: str, name: str, purpose: str, status: str = "BOOK", currency: str = "EUR"
) -> str:
    party = "Cdtr" if amount.startswith("-") else "Dbtr"
    return (
        f'<Ntry><Amt Ccy="{currency}">{amount.lstrip("-")}</Amt>'
        f"<CdtDbtInd>{_side(amount)}</CdtDbtInd><Sts>{status}</Sts>"
        f"<BookgDt><Dt>2026-06-{day:02}</Dt></BookgDt><ValDt><Dt>2026-06-{day:02}</Dt></ValDt>"
        f"<NtryDtls><TxDtls><RltdPties><{party}><Nm>{name}</Nm></{party}></RltdPties>"
        f"<RmtInf><Ustrd>{purpose}</Ustrd></RmtInf></TxDtls></NtryDtls></Ntry>"
    )


def camt_statement(
    txs: list[Tx] = TXS,
    iban: str = IBAN,
    balance: str | None = "1500.00",
    balance_day: int = 30,
    currency: str = "EUR",
    extra: str = "",
) -> str:
    bal = ""
    if balance is not None:
        bal = (
            "<Bal><Tp><CdOrPrtry><Cd>CLBD</Cd></CdOrPrtry></Tp>"
            f'<Amt Ccy="{currency}">{balance.lstrip("-")}</Amt>'
            f"<CdtDbtInd>{_side(balance)}</CdtDbtInd>"
            f"<Dt><Dt>2026-06-{balance_day:02}</Dt></Dt></Bal>"
        )
    entries = "".join(camt_entry(*t, currency=currency) for t in txs)
    return (
        f"<Stmt><Acct><Id><IBAN>{iban}</IBAN></Id><Ccy>{currency}</Ccy></Acct>"
        f"{bal}{entries}{extra}</Stmt>"
    )


def camt(*statements: str, encoding: str = "UTF-8") -> bytes:
    body = "".join(statements or [camt_statement()])
    return (
        f'<?xml version="1.0" encoding="{encoding}"?>'
        '<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.02">'
        f"<BkToCstmrStmt>{body}</BkToCstmrStmt></Document>"
    ).encode(encoding)


def _de(amount: str) -> str:
    return f"{abs(Decimal(amount)):.2f}".replace(".", ",")


def mt940_statement(
    txs: list[Tx] = TXS,
    account: str = IBAN,
    balance: str = "1500.00",
    balance_day: int = 30,
    currency: str = "EUR",
) -> str:
    lines = [":20:STARTUMS", f":25:{account}", ":28C:1/1", f":60F:C260601{currency}0,00"]
    for day, amount, name, purpose in txs:
        mark = "D" if amount.startswith("-") else "C"
        lines.append(f":61:2606{day:02}06{day:02}{mark}{_de(amount)}NMSCNONREF")
        lines.append(f":86:166?00Booking?20{purpose}?32{name}")
    mark = "D" if balance.startswith("-") else "C"
    lines.append(f":62F:{mark}2606{balance_day:02}{currency}{_de(balance)}")
    return "\r\n".join(lines) + "\r\n-\r\n"


def mt940(*statements: str, encoding: str = "utf-8") -> bytes:
    return "".join(statements or [mt940_statement()]).encode(encoding)


def _ofx_tx(n: int, tx: Tx, leaf: bool) -> str:
    day, amount, name, purpose = tx

    def el(tag: str, value: str) -> str:
        return f"<{tag}>{value}</{tag}>\n" if leaf else f"<{tag}>{value}\n"

    return (
        "<STMTTRN>\n"
        + el("TRNTYPE", "OTHER")
        + el("DTPOSTED", f"202606{day:02}230000[-8:PST]")
        + el("TRNAMT", amount)
        + el("FITID", f"ID{day:02}{n}")
        + el("NAME", name)
        + el("MEMO", purpose)
        + "</STMTTRN>\n"
    )


def ofx(
    txs: list[Tx] = TXS,
    account: str = IBAN,
    balance: str | None = "1500.00",
    currency: str | None = "EUR",
    xml: bool = False,
    encoding: str = "cp1252",
) -> bytes:
    def el(tag: str, value: str) -> str:
        return f"<{tag}>{value}</{tag}>\n" if xml else f"<{tag}>{value}\n"

    header = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<?OFX OFXHEADER="200" VERSION="211"?>\n'
        if xml
        else "OFXHEADER:100\nDATA:OFXSGML\nVERSION:102\nCHARSET:1252\n\n"
    )
    ledger = ""
    if balance is not None:
        ledger = (
            f"<LEDGERBAL>\n{el('BALAMT', balance)}{el('DTASOF', '20260630120000')}</LEDGERBAL>\n"
        )
    body = (
        "<OFX>\n<BANKMSGSRSV1>\n<STMTTRNRS>\n<STMTRS>\n"
        + (el("CURDEF", currency) if currency else "")
        + f"<BANKACCTFROM>\n{el('BANKID', '37040044')}{el('ACCTID', account)}"
        + f"{el('ACCTTYPE', 'CHECKING')}</BANKACCTFROM>\n<BANKTRANLIST>\n"
        + "".join(_ofx_tx(n, t, xml) for n, t in enumerate(txs))
        + f"</BANKTRANLIST>\n{ledger}</STMTRS>\n</STMTTRNRS>\n</BANKMSGSRSV1>\n</OFX>\n"
    )
    return (header + body).encode("utf-8" if xml else encoding)
