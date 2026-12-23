"""Synthetic bank exports: invented names, IBANs with the check digits 00."""

GERMAN_GIRO = """Kontonummer:;DE00 0000 0000 0000 0000 00;

Zeitraum:;01.11.2026 - 30.11.2026;
Kontostand:;"1.000,00 €";

Buchungstag;Wertstellung;Begünstigter/Zahlungspflichtiger;Verwendungszweck;IBAN;Betrag (€)
02.11.2026;03.11.2026;Bäckerei Müller;Brötchen;DE00123456780000000001;-1.234,56
04.11.2026;04.11.2026;Beispiel GmbH;Gehalt;DE00123456780000000002;3.000,00
""".encode("cp1252")

ENGLISH = b"""Date,Payee,Description,Reference,Amount,Currency
2026-10-01,"Example Shop, Ltd.",Order 1,first,"-1,234.56",EUR
2026-10-02,Employer,Salary,,"2,000.00",EUR
2026-10-03,Employer,Zero,,0.00,EUR
"""

DEBIT_CREDIT = (
    b"Datum\tEmpfaenger\tSoll\tHaben\n"
    b"01.09.2026\tShop A\t10,00\t\n"
    b"02.09.2026\tShop B\t-5,50\t\n"
    b"03.09.2026\tShop C\t\t99,00\n"
)

BROKER = b"""date;type;description;amount;fee;currency
2026-03-01T09:30:00+01:00;Buy;Example World ETF;-500,00;0,00;EUR
2026-03-02 10:00:00;Interest;Interest;12,34;0,00;EUR
"""

MULTILINE = b"""Datum;Betrag;Verwendungszweck
01.08.2026;-1,00;"Line one; still one

Line two"
02.08.2026;-2,00;single
"""

FOOTER = b"""Datum;Betrag;Verwendungszweck;Notiz
01.07.2026;-1,00;a;
02.07.2026;-2,00;b;

Summe Ausgaben;;;
;;Ende der Liste;
"""
