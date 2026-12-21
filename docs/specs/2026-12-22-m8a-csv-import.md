# Milestone 8a – CSV import

Part of milestone 8. Stored credentials and the Scalable connector are separate parts.

Status: built overnight on the maintainer's go-ahead without a review round; every call below is the
orchestrator's and open to be overturned.

## Intent

Get transactions of any bank or broker into Ebbflow from the CSV file it exports, so nobody has to wait for a connector.

## Goals

- Upload a file, check a preview with guessed columns, correct them, import. Importing overlapping files creates no duplicates.
- Imported accounts behave like synced ones: categories, overview, contracts, forecast.

## Non-goals

Bank-specific presets (we have no verified sample files), Excel, PDF, portfolio positions, editing or adding single
transactions, importing into an account that a bank connector syncs (both sources word their texts differently,
which would double every transaction).

## Approaches

| | Approach | Trade-off | Decision |
|---|---|---|---|
| **A** | **Generic reader, guessed column mapping, user confirms** | Works for any bank; one extra step | **Chosen** |
| B | One parser per bank | No extra step; needs real samples and breaks with every format change | Later, on top of A |

## Data model

No new table. A CSV account is a connection with `connector_id = "csv"` and exactly one account
(`external_id = "csv"`). The mapping used last is stored in `connection.fields` as names of columns,
so the next file of the same account needs no mapping. File contents are not stored; `transaction.raw` holds the row.

## Reading

- UTF-8 (with or without BOM), else Windows-1252. Delimiter `;`, `,`, tab or `|`, standard quoting (an unclosed quote makes the file unreadable). At most 5 MB, 50,000 rows and 200
  columns; column names are cut to 64 characters.
- Bank exports often start with some lines of account information: the header is the first row with at least three
  non-empty cells, none of them a date, whose following row contains a date and has the same number of cells, or
  covers every named column with nothing but empty cells beyond them (an extra delimiter at the end of the header or
  of the data rows does not matter, empty last columns neither). The delimiter whose rows fit its header best wins.
- Mapping: `date` (required), `amount` **or** `debit` + `credit` (required), `value_date`, `counterparty`, `iban`, `purpose`
  (one or more, joined with a space), `currency`. Guessed from common German and English column names.
- Dates: `dd.mm.yyyy`, `dd.mm.yy`, `yyyy-mm-dd` (also with a time behind it), `dd/mm/yyyy`; one format per file, guessed.
- Amounts: German (`1.234,56`) or English (`1,234.56`); one style per file, guessed from all values; when both are
  possible (`1.234`) the file is ambiguous and the user has to choose. A trailing `-`, `+`, a currency sign, a
  three-letter currency code before or after the number (`12,00 EUR`, `EUR -12,00`) and thin or non-breaking spaces
  are accepted. More than two decimals are an error, not rounded.
  `debit` always counts as negative, `credit` as positive.
- Rows without date and amount (totals, footers) are skipped and counted, and so are the closing lines after the last
  row with a readable date whose date cell contains no digit (`Summe;;;1,00`). Any other row with only one of them, an unreadable value or
  another currency than the account is an error, as is a
  currency code in an amount cell that differs from the account's or from the row's currency column. **Any error stops the whole import**; the response names line and column.

## Duplicates

Same keys as for bank data (hash of day, amount, counterparty, IBAN, purpose and occurrence). This relies on a file containing
whole days. A different mapping for a later file changes the texts and with them the keys; that is why the mapping is remembered.

## Balance

CSV files rarely contain a usable balance. The user can enter the balance and its date with each import; without one the account
is missing from balances and forecast until a balance is entered, and the page says so.

## API

Content travels as base64 in JSON, because the API only accepts JSON (cross-site protection).

- `POST /api/imports/preview` `{content, connection_id?, mapping?, date_format?, decimal?}` → delimiter-independent result:
  `{columns, mapping, date_format, decimal, decimal_ambiguous, rows: first 10 parsed, total, skipped, errors: first 20 {line, column, message}}`.
  Nothing is stored.
- `POST /api/imports` `{content, mapping, date_format, decimal, connection_id | account: {label, kind, currency}, balance?, balance_date?}`
  → `{connection_id, account_id, new, duplicates, skipped}`; 422 with the error list when a row is wrong. An import waits for a running deletion or another import of the same account;
  404 when the account is deleted
- Unreadable file, no header found, too large → 422 with a readable message. Messages name lines and columns, never cell contents.

## Interface

**Connections** gets "Import CSV": choose a file, new or existing CSV account, check columns and preview, optional balance, import, result.
CSV accounts show "Import file" instead of "Sync".
