# Contributing

Bug reports, ideas and pull requests are welcome. For anything bigger than a fix, please open an issue
first, so we can agree on the direction before you spend time on it.

**Never post real bank data.** Remove names, IBANs, amounts and login data from logs, screenshots and
files before you attach them to an issue or a pull request.

## Good places to start

- **Merchant rules.** Is a merchant not recognised? Add it to
  [`default_rules.py`](backend/ebbflow/default_rules.py).
- **A connector for your bank.** See [below](#adding-a-connector).
- **Translations.** All interface texts are in [`frontend/i18n/locales`](frontend/i18n/locales).

## Ground rules

- Every feature and fix comes with automated tests. Tests never contact a real bank; use invented or
  recorded and anonymised responses.
- No credentials, real IBANs or real transactions in code, fixtures, logs or commits.
- Money is `Decimal` in Python and `NUMERIC(14,2)` in Postgres, never a float.
- Ebbflow only reads from banks. Payments and other write access are out of scope.
- API types in the frontend are generated, not written by hand.

## Development setup

Prerequisites: Docker, [uv](https://docs.astral.sh/uv/), pnpm 10 and Node 22.

```sh
docker compose up -d --wait db                   # Postgres on 127.0.0.1:5442
(cd backend && uv sync && uv run alembic upgrade head)   # create the schema
```

Then, in two terminals:

```sh
cd backend && uv run uvicorn ebbflow.main:app --reload --port 8010   # API on http://127.0.0.1:8010
cd frontend && pnpm install && pnpm dev                              # app on http://127.0.0.1:3000
```

The whole stack runs with `docker compose up --build -d`. In development, reset a forgotten
password with `(cd backend && uv run python -m ebbflow.reset_password)`.

Tests and checks (from the repository root):

```sh
# backend (needs the db service; the tests use the ebbflow_test database)
(cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy . && uv run pytest)
# frontend
(cd frontend && pnpm lint && pnpm typecheck && pnpm test:unit)
# end to end: needs the full compose stack running and a one-time `pnpm exec playwright install chromium`
(cd frontend && pnpm test:e2e)
```

The e2e suite needs the full compose stack with the demo bank switched on
(`EBBFLOW_ENABLE_DEMO_CONNECTOR=true docker compose up --build -d --wait`) and no local uvicorn on
port 8010. It stops and restarts the compose `db` and `backend` containers while it runs.
Export the same variable in the shell that runs `pnpm test:e2e` (or put it in `.env`, which compose reads too): the suite restarts the backend through
`docker compose`, which would otherwise bring it back with the demo bank off. `pnpm test:e2e` also
writes demo connections, accounts and transactions into the running stack's database, so run it
against a dev stack, not one that holds your real bank data. On a fresh database it sets the
password `ebbflow-e2e-password`; if the stack already has another one, pass it as `E2E_PASSWORD`
(the tests never reset it).

The frontend's API types are generated from the backend's OpenAPI schema. After changing an
endpoint, regenerate and commit both files:

```sh
(cd backend && uv run python -m ebbflow.openapi_export ../frontend/openapi.json)
(cd frontend && pnpm gen:api)    # writes app/types/api.d.ts
```

CI fails when they are out of date.

Every published port is bound to `127.0.0.1` only, and `scripts/check-compose-ports.sh` enforces
that for the compose file. To reach Ebbflow from another device, see [Phone and remote access](docs/remote-access.md).

## Adding a connector

A connector is one folder in [`backend/ebbflow/connectors`](backend/ebbflow/connectors) with a class that
follows the `Connector` protocol in [`base.py`](backend/ebbflow/connectors/base.py). It lists the
credential fields it needs and implements `sync`, which hands accounts, balances and transactions to
Ebbflow and can ask the user for an approval or a TAN. Register it in
[`connectors/__init__.py`](backend/ebbflow/connectors/__init__.py). The interface builds the login form
from the fields, so no frontend code is needed. [`demo.py`](backend/ebbflow/connectors/demo.py) is a
small, complete example.

The [design document](docs/specs/2026-12-13-ebbflow-design.md) explains the architecture.

## License

Contributions are published under the [AGPL-3.0](LICENSE), like the rest of the project.
