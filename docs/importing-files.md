# Importing files

Any bank or broker that exports your transactions works without a connector: as camt.052/053 (XML), MT940,
OFX/QFX or CSV. Ebbflow recognises the format from the content. On
**Verbindungen** (Connections) choose **Datei importieren** (Import file), pick the file and give the
account a label, type and currency. For CSV, Ebbflow guesses the columns, the date format and the decimal
mark; check them in the preview and correct what is wrong. Nothing is stored until you import, and
a single unreadable row stops the whole import and is named. For the next file use
**Datei importieren** (Import file) on that account: the columns are remembered and transactions you
already have are skipped.

- **One format per account.** Each format words transactions differently, so later files of an account need the
  format of the first. A file has to contain a single account; files of another IBAN are refused.
- **Balance.** camt, MT940 and OFX files usually contain it; you can correct it. CSV files rarely do. Enter it with the import; without one the account is
  missing from the total balance and the forecast.
- **Whole days only.** Duplicates are recognised per day, so export complete days. Use the same
  columns for later files of an account, or transactions can appear twice.
- **No bank presets yet.** You check the guessed columns yourself the first time.
- **Files.** At most 5 MB and 50,000 rows. CSV in UTF-8 or Windows-1252, not UTF-16. ZIP, Excel and PDF
  files are not supported.
- **Not on top of a connector.** Do not import data a connector already syncs: both word their texts
  differently, so every transaction would appear twice. An imported account is always an account of its own.
