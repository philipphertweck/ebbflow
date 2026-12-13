# Roadmap

The single source of truth for what is planned and where it stands. Overall design:
[docs/specs/2026-12-13-ebbflow-design.md](specs/2026-12-13-ebbflow-design.md).

Each milestone gets a spec in `docs/specs/` and a plan in `docs/plans/` before work starts, and is
done when its tests pass in CI.

| # | Milestone | Done when | Status |
|---|---|---|---|
| 1 | **Foundation** | Backend (FastAPI), frontend (Nuxt 4) and Postgres start with `docker compose up`; frontend shows backend health; lint, type checks and one test per app run in CI | done: [plan](plans/2026-12-13-m1-foundation.md) |
| 2 | **DKB connector (FinTS)** | User enters login + PIN, approves in the DKB app; accounts and transactions are stored without duplicates on re-sync; frontend lists them in a table | plan ready: [spec](specs/2026-12-13-m2-dkb-fints.md), [plan](plans/2026-12-13-m2-dkb-fints.md) |
| 3 | Trade Republic connector (`pytr`) | Cash account transactions and portfolio positions are synced | planned |
| 4 | Categorization | Rule-based categories, rules learned from user corrections, shared default rules for German merchants | planned |
| 5 | Overviews | Spending per category and month, charts, account balances over time | planned |
| 6 | Forecasts | Recurring payments (contracts, salary) detected; projected balance for month end and next 3 months | planned |
| 7 | Login, mobile, remote access | User login, PWA, safe to reach over Tailscale | planned |
| 8 | More connectors and stored credentials | Scalable Capital (bot or MCP), encrypted stored credentials, CSV import | planned |

## Open prerequisites

- [ ] FinTS product registration for "Ebbflow" (submitted 2026-12-13, waiting for the number; needed for milestone 2; the maintainer registers once, the number becomes a release secret): https://www.fints.org/de/hersteller/produktregistrierung

## Notes for milestone 2 (from the milestone 1 review)

- Test isolation: tests only hit the test database for code that goes through FastAPI dependencies. Before the sync thread or a startup hook exists, point `EBBFLOW_DATABASE_URL` at the test database in `conftest.py` (or inject a sessionmaker), and read settings such as `enable_demo_connector` through `Depends(get_settings)`.
- Migrations: add a declarative `Base` with a `naming_convention` and wire it into `migrations/env.py` as `target_metadata`; decide the revision id convention (`file_template` or `--rev-id`); move `engine.dispose()` in `env.py` into `finally`.
- Reset the test schema at session start, so edited unreleased migrations don't leave a stale test database.
- Start the models with one shared money type (`Decimal` / `NUMERIC(14,2)`) and add log redaction for secrets.
- Add a test that the API client shares the rolled-back test session, with the first endpoint that writes.
- Give the backend a restart policy and a healthcheck (startup marks interrupted sync runs as failed, which assumes restarts).
- The frontend proxy has no upstream timeout; fine while sync is start-then-poll.
