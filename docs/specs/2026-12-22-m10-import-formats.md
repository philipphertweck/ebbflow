# Milestone 10 – More import formats

Status: the maintainer asked to catch up quickly with comparable apps and left the details open; every call below is the
orchestrator's and open to be overturned.

## Intent

Banks also export standard formats that need no column mapping and often contain the balance. Take them as they are.

## Goals

- Import camt.052/053 (XML), MT940 and OFX/QFX (1.x SGML and 2.x XML) through the existing import dialog, format detected
  from the content, not from the file name.
- Take over the closing balance when the file contains one.

## Non-goals

ZIP archives, QIF, MoneyMoney databases, Excel, PDF, securities in OFX, several accounts from one file.

## Approaches

| | Approach | Trade-off | Decision |
|---|---|---|---|
| **A** | **Same endpoints; the preview says which format it found, mapping only for CSV** | One dialog, one import path with the same locks | **Chosen** |
| B | Own endpoints per format | Doubles the storing code | Rejected |

## Reading

- Same limits as CSV: 5 MB, 50,000 transactions. XML only through `defusedxml`. camt and MT940 use the parsers of the DKB connector
  (`rows_from_camt`, `rows_from_mt940`, moved to a shared module when that is cleaner); OFX gets an own small reader. No new dependency.
- Only booked transactions. Amounts stay `Decimal`; more than two decimals is an error.
- A file with more than one account, or a currency other than the account's, is refused with a message. Several statements of the same
  account in one file are fine. Messages never contain contents of the file (no IBAN, no names).
- Any unreadable transaction stops the whole import, as with CSV; nothing is dropped silently.
- OFX: `FITID` is the bank's id of a transaction. Dates `YYYYMMDD...` count as the written day, without time zone conversion.
- Closing balance: camt `CLBD` (booked), MT940 `:62F:`, OFX `LEDGERBAL`; the one with the latest date in the file.

## Duplicates

Keys come from `assign_keys` as before. Different formats word the same transaction differently, so an account keeps the format of
its first import: `connection.fields.format` (missing = csv). Another format is refused (409) with a message that names
both formats. The known limits of CSV stay: a file has to contain whole days.

The account's IBAN from the file is stored in `account.iban`, so transfers between own accounts are recognized. A later file with
another IBAN is refused (409), which prevents importing into the wrong account.

## API

- `POST /api/imports/preview`: the response gets `format` (`csv`, `camt`, `mt940`, `ofx`), `currency`, `balance` and `balance_date`
  (null for CSV). For the new formats `columns` is empty and `mapping`, `date_format`, `decimal` are null.
- `POST /api/imports`: `mapping`, `date_format` and `decimal` are required for CSV (422 without) and ignored otherwise. `balance` given by the
  client wins; without one the balance of the file is stored.

## Interface

The dialog is called "Import file". For the new formats it skips the column step, shows format, preview and the balance found, which
can be corrected. Everything else stays.
