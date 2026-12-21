# Ebbflow – Design

Status: approved direction, 2026-12-13. Milestone details get their own spec when we reach them.

## Intent

A self-hosted, open-source alternative to Finanzguru and Finanzfluss Copilot. It pulls in bank and
broker accounts, categorizes spending, shows where the money goes and forecasts what is coming.

It starts as the maintainer's own tool (DKB, Trade Republic, Scalable Capital) but is public from day
one: anyone can host it and add connectors for their own banks. A hosted version may follow later,
using commercial bank aggregators (finAPI, Tink, …) as additional connectors.

## Goals

- Pluggable connectors: one folder per bank, one shared interface, contributors add banks without
  touching the core.
- Semi-automatic sync is fine: the user clicks "sync", approves in the bank app, the connector does
  the rest. Bots (Playwright) are allowed where no API exists.
- Built step by step in milestones (see [ROADMAP](../ROADMAP.md)); each milestone is usable and tested.
- Runs with `docker compose up`.

## Non-goals (for now)

- Payments or any write access to bank accounts. Ebbflow only reads.
- Multi-tenant hosting. The data model should not block it, but nothing is built for it yet.
- Native mobile apps. Mobile comes as a PWA (milestone 7).

## Anti-goals

- Credentials leaking: no credentials in code, logs, test fixtures or the repo.
- Tests that hit real banks. CI never talks to a bank.
- Money as floating point. Amounts are `Decimal` / `NUMERIC(14,2)` everywhere.
- A "everything at once" codebase. Features land milestone by milestone.

## Constraints

- FinTS needs a product registration number from the Deutsche Kreditwirtschaft (free; form at
  https://www.fints.org/de/hersteller/produktregistrierung, sent to registrierung@hbci-zka.de;
  usually 10–15 working days). Per the DK FAQ, the number belongs to the application users
  recognize by name, so **Ebbflow registers once as a product**; self-hosters do not register.
  - The number is never committed. It is a GitHub environment secret that the release workflow builds
    into the official Docker image (the approach other open-source FinTS apps use).
  - The backend reads it from `EBBFLOW_FINTS_PRODUCT_ID`, which the official image sets. People
    building from source or running a fork set their own registered number.
  - Library registration numbers (e.g. for `python-fints`) must not be used in production, per the FAQ.
- FinTS is German-only. It reaches most classic German banks (Sparkassen, Volks- und
  Raiffeisenbanken, Sparda, DKB, …); neobanks and brokers (N26, Trade Republic, Scalable) mostly do
  not offer it. The official FinTS bank list is only available to registered products. Users outside
  Germany are served by PSD2 providers such as Enable Banking (later connector).
- Trade Republic and Scalable Capital have no official API. Trade Republic goes through `pytr`
  (unofficial, may break); Scalable through a bot or its AI-assistant (MCP) interface, not yet verified.
- License AGPL-3.0.
- Every feature ships with automated tests (unit, integration, e2e where it has UI).

## Approaches considered

| | Approach | Trade-off | Decision |
|---|---|---|---|
| A | Build on [Sure](https://github.com/we-promise/sure) (Rails), add missing connectors | Least code (Sure already has Trade Republic, Enable Banking, categorization, recurring transactions). No own product, Rails, competes with a 19k-star upstream. | Rejected: maintainer wants an own product |
| B | Nuxt core in TypeScript, connectors as separate processes in any language | Matches maintainer's stack; two runtimes; process protocol to design | Superseded by C' |
| C | All TypeScript (`lib-fints`, port of `pytr`) | One language; Trade Republic port is extra, fragile work | Rejected |
| **C'** | **Python backend (FastAPI) + Nuxt frontend** | The mature libraries are Python (`python-fints`, `pytr`, Playwright for Python); connectors run in-process, no process protocol needed. Two languages across frontend/backend. | **Chosen** |

## Architecture

```
frontend/  Nuxt 4 (TypeScript, Nuxt UI) ── HTTP/JSON ──▶  backend/  FastAPI (Python 3.13)
                                                              │
                                                              ├── ebbflow/connectors/<bank>/
                                                              └── PostgreSQL (SQLAlchemy 2, Alembic)
```

- **Backend**: FastAPI, SQLAlchemy 2 (async not required), Alembic migrations, pydantic-settings for
  configuration. Tooling: `uv`, `pytest`, `ruff`.
- **Frontend**: Nuxt 4 with Nuxt UI. API types are generated from the backend's OpenAPI schema
  (`openapi-typescript`), never written by hand. Tooling: `pnpm`, Vitest, Playwright.
- **Database**: PostgreSQL 17.
- **Dev setup**: `docker compose up` runs everything; for development, compose runs only Postgres and
  the apps run locally with hot reload.
- **CI**: GitHub Actions runs lint, type checks and all tests for both apps on every push and PR.

### Connector interface

Each connector lives in `backend/ebbflow/connectors/<id>/` and implements:

```python
class Connector(Protocol):
    id: str                       # "dkb"
    name: str                     # "DKB"
    credential_fields: list[Field]  # what the sync form asks for, e.g. login, PIN

    def sync(self, credentials: dict[str, str], since: date, challenge: ChallengeHandler) -> SyncResult:
        """Return accounts and their transactions booked on or after `since`."""
```

`ChallengeHandler` is how a connector talks to the user during a sync:

- `challenge.await_approval(message)` – "Please approve in the DKB app". The connector keeps polling
  the bank itself (decoupled TAN); the UI just shows the message.
- `challenge.ask(message) -> str` – the user must type something (e.g. a TAN). The UI shows an input;
  the answer is posted back.

`credential_fields` entries are `Field(name, label, type, secret: bool)`. The frontend renders the
sync form generically from them, so a new connector needs no frontend code.

### Sync runtime

- The backend runs as **one worker process**. A sync runs in a worker thread, because connector
  libraries are blocking.
- Live runs are held in an in-memory registry. `challenge.ask()` blocks the thread on an event; the
  HTTP endpoint that receives the user's answer sets it.
- The frontend starts a sync, then polls the sync run for its status (`running`,
  `awaiting_approval`, `awaiting_input`, `done`, `failed`).
- Approval and input time out after 5 minutes; the run then fails with a clear message.
- A second sync for a connection that already has a live run is rejected (HTTP 409).
- On startup, runs still marked `running` or `awaiting_*` are set to `failed` ("interrupted").

### Sync window and duplicates

- First sync fetches the last 365 days, or as far back as the bank allows. Re-syncs start at the
  latest stored booking date minus 14 days of overlap. Windows always start at a day boundary.
- Only booked transactions are stored; pending ones are ignored for now.
- FinTS gives no stable transaction id, so DKB always uses the hash path for `external_key`. The
  occurrence index counts identical rows within one booking day, which is stable because a window
  always contains whole days.
- Known limit: if the bank later changes a booked row's text, it is stored as a new row. Accepted
  for now.
- All accounts a connection returns are synced. Accounts the bank stops returning keep their data.

### Demo connector

A `demo` connector returns generated accounts and transactions and walks through the approval and
input states. It is enabled with `EBBFLOW_ENABLE_DEMO_CONNECTOR=true` and is used by e2e tests and by
anyone who wants to try Ebbflow without a bank.

### Data model (milestone 2)

- `connection`: id, connector_id, label, login (not secret), created_at
- `account`: id, connection_id, external_id (IBAN or bank id), name, currency
- `balance_snapshot`: account_id, date, balance – one row per account per sync day, so milestone 5
  can show balances over time
- There is no `user_id`: one installation is one household, also with the milestone 7 login.
- `transaction`: id, account_id, external_key, booking_date, value_date, amount, currency,
  counterparty_name, counterparty_iban, purpose, raw (JSON)
  - unique `(account_id, external_key)` so re-syncs never duplicate
  - `external_key` = bank-provided id when available, otherwise a hash of booking date, amount,
    counterparty, purpose and an occurrence index for identical same-day rows
- `sync_run`: id, connection_id, status, message, started_at, finished_at, error

### Credentials

Milestone 2: the login is stored on the connection (not secret). The PIN comes in the body of the
"start sync" request and is handed to the sync thread as a local value. It is never written to the
database, logs, `sync_run.message` or `sync_run.error`; request logging redacts secret fields and
error messages are scrubbed before they are stored. Storing credentials (encrypted with a key from
the environment) comes with milestone 8.

### Security

Ebbflow binds to localhost only (`127.0.0.1` port bindings in compose). Since milestone 7 everything
is behind one household password; remote access goes through Tailscale, see the
[M7 spec](2026-12-22-m7-login-pwa.md). Logs never contain credentials or full transaction data.

## Testing

- Backend: pytest against a real Postgres (compose locally, service container in CI). Alembic
  migrates the test database once per session; each test runs in a transaction that is rolled back.
- Connectors: tested against recorded/mocked bank responses (fixtures scrubbed of personal data).
- Frontend: Vitest for logic, Playwright e2e against the running stack using the demo connector.
- Real banks are tested by hand. Milestone 2 starts with a short spike: run `python-fints` against
  the maintainer's DKB account with app approval, once the FinTS product ID exists. A milestone with
  a real-bank connector is done when its mocked tests pass in CI and the maintainer's manual sync
  succeeded.

## Milestones

See [ROADMAP.md](../ROADMAP.md). Each milestone gets a spec (`docs/specs/`) and an implementation
plan (`docs/plans/`) before it is built.

## Calls made during design review

Decided by the orchestrator after a builder review, open for the maintainer to overturn: one worker
process with in-memory live runs, 5-minute timeouts, 409 on concurrent syncs; 365-day first sync and
14-day overlap; booked transactions only; balance snapshots; generic credential forms; demo
connector; rollback-per-test database setup; no `user_id` before milestone 7.

## Left to the builder

Folder layout inside each app, component choices within Nuxt UI, exact endpoint names, migration
naming, CI job layout.
