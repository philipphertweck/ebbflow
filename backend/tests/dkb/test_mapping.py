import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from fints.utils import mt940_to_array

from ebbflow.connectors.dkb.mapping import rows_from_camt, rows_from_mt940

FIX = Path(__file__).parent / "fixtures"


def test_mt940_rows() -> None:
    txs = mt940_to_array((FIX / "statement.mt940").read_text())
    rows = rows_from_mt940(txs, "EUR")
    assert len(rows) == 2
    debit, credit = rows
    assert debit.amount == Decimal("-12.34") and debit.currency == "EUR"
    assert debit.booking_date == date(2026, 12, 2)
    assert debit.counterparty_name == "Demo Supermarkt"
    assert debit.counterparty_iban == "DE00000000000000000001"
    assert credit.amount == Decimal("2450.00")
    assert credit.counterparty_iban is None  # missing key tolerated
    json.dumps([r.raw for r in rows])  # raw is JSON-safe


def test_mt940_missing_keys_and_entry_date() -> None:
    tx = SimpleNamespace(
        data={"date": date(2026, 12, 5), "amount": SimpleNamespace(amount=Decimal("-1.00"))}
    )
    [row] = rows_from_mt940([tx], "EUR")
    assert row.booking_date == date(2026, 12, 5) and row.value_date == date(2026, 12, 5)
    assert row.counterparty_name is None and row.purpose is None
    assert row.counterparty_iban is None


def test_camt_rows_booked_only() -> None:
    rows = rows_from_camt((FIX / "statement.camt052.xml").read_bytes())
    assert len(rows) == 2  # PDNG ignored
    debit, credit = rows
    assert debit.amount == Decimal("-12.34") and debit.currency == "EUR"
    assert debit.booking_date == date(2026, 12, 2) and debit.value_date == date(2026, 12, 3)
    assert debit.counterparty_name == "Demo Supermarkt"  # creditor for debits
    assert debit.counterparty_iban == "DE00000000000000000001"
    assert debit.purpose == "Einkauf Kassenbon 1"
    assert debit.bank_id == "DEMOREF1"
    assert credit.amount == Decimal("2450.00") and credit.value_date is None
    assert credit.counterparty_name == "Demo Arbeitgeber GmbH"  # debtor for credits
    assert credit.bank_id is None
    json.dumps([r.raw for r in rows])
