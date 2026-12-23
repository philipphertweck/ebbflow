# Roadmap

The single source of truth for what is planned and where it stands. Overall design:
[docs/specs/2026-12-13-ebbflow-design.md](specs/2026-12-13-ebbflow-design.md).

Each milestone gets a spec in `docs/specs/` and a plan in `docs/plans/` before work starts, and is
done when its tests pass in CI.

| # | Milestone | Done when | Status |
|---|---|---|---|
| 1 | **Foundation** | Backend (FastAPI), frontend (Nuxt 4) and Postgres start with `docker compose up`; frontend shows backend health; lint, type checks and one test per app run in CI | done: [plan](plans/2026-12-13-m1-foundation.md) |
| 2 | **DKB connector (FinTS)** | User enters login + PIN, approves in the DKB app; accounts and transactions are stored without duplicates on re-sync; frontend lists them in a table | in progress: [spec](specs/2026-12-13-m2-dkb-fints.md), [plan](plans/2026-12-13-m2-dkb-fints.md) |
| 3 | Trade Republic connector (`pytr`) | Cash account transactions and portfolio positions are synced | built, first real sync pending: [spec](specs/2026-12-22-m3-trade-republic.md), [plan](plans/2026-12-22-m3-trade-republic.md) |
| 4 | Categorization | Rule-based categories, rules learned from user corrections, shared default rules for German merchants | done: [spec](specs/2026-12-21-m4-categorization.md), [plan](plans/2026-12-21-m4-categorization.md) |
| 5 | Overviews | Spending per category and month, charts, account balances over time | done: [spec](specs/2026-12-21-m5-overviews.md), [plan](plans/2026-12-21-m5-overviews.md) |
| 6 | Forecasts | Recurring payments (contracts, salary) detected; projected balance for month end and next 3 months | done: [spec](specs/2026-12-21-m6-forecasts.md), [plan](plans/2026-12-21-m6-forecasts.md) |
| 7 | Login, mobile, remote access | One household password, PWA, safe to reach over Tailscale | done: [spec](specs/2026-12-22-m7-login-pwa.md), [plan](plans/2026-12-22-m7-login-pwa.md) |
| 8 | More connectors and stored credentials | Scalable Capital (bot or MCP), encrypted stored credentials, CSV import | CSV import done: [spec](specs/2026-12-22-m8a-csv-import.md), [plan](plans/2026-12-22-m8a-csv-import.md); rest planned |
| 9 | Budgets and savings goals | A monthly budget per category and savings goals with progress, on their own page and on the overview | done: [spec](specs/2026-12-22-m9-budgets-goals.md), [plan](plans/2026-12-22-m9-budgets-goals.md) |
| 10 | More import formats | camt, MT940 and OFX/QFX files can be imported like CSV | done: [spec](specs/2026-12-22-m10-import-formats.md), [plan](plans/2026-12-22-m10-import-formats.md) |
| 11 | Working with transactions | Notes, tags, splitting a transaction over categories, later corrections by Trade Republic are taken over | done: [spec](specs/2026-12-22-m11-transactions.md), [plan](plans/2026-12-22-m11-transactions.md) |
| 12 | Depot history and capital income | Depot value over time; interest, dividends and taxes per year as help for the tax return | done: [spec](specs/2026-12-22-m12-depot-tax.md), [plan](plans/2026-12-22-m12-depot-tax.md) |
| 13 | Redesign and customizable dashboard | One visual system on every page, desktop and phone; the overview is made of blocks the user arranges | in progress: [spec](specs/2026-12-23-m13-redesign-dashboard.md), [plan](plans/2026-12-23-m13-redesign-dashboard.md) |
| – | German/English interface | All interface texts in German (default) and English, language switcher, locale formats | done: [spec](specs/2026-12-14-i18n.md), [plan](plans/2026-12-14-i18n.md) |
| – | Delete connections | A connection and its data can be deleted after a confirmation | done: [spec](specs/2026-12-20-delete-connection.md), [plan](plans/2026-12-20-delete-connection.md) |

## Open prerequisites

- [ ] FinTS product registration for "Ebbflow" (submitted 2026-12-13, waiting for the number; needed for milestone 2; the maintainer registers once, the number becomes a release secret): https://www.fints.org/de/hersteller/produktregistrierung

## Notes for milestone 2 (from the milestone 1 review)

- The frontend proxy has no upstream timeout; fine while sync is start-then-poll.

## Open questions for the first DKB sync

- Does the bank's polling limit cover our 5-minute approval window?
- Does the bank report which operations each account supports? If not, every account reads as unsupported.
- Do credit card, Tagesgeld and Festgeld have an IBAN usable for balances and transactions?
- Credit card statements: MT940 or camt?
- Real MT940 `:86:` layout: does the counterparty IBAN split hold?
- A new system id is requested on every sync; how does the bank react? Two approvals per sync are expected.
- camt entries without a status count as booked.
- MT940 storage period is unknown, so the first 365-day sync is not clamped for those accounts.
- Other python-fints errors that are not FinTS errors still reach the generic "Unexpected error" path; see what a real run produces.
- With several approval devices registered, the TAN medium is chosen only after the login approval; does DKB accept the login without one?
- Which codes does DKB return for a declined approval? Some (9340, 9910, 9930, 9931, 9942) read as "check login name and PIN".
