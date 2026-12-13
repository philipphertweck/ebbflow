# Ebbflow

**Open-source personal finance you host yourself.**

Ebbflow aims to pull in your bank and broker accounts, categorize your spending, show where your
money goes and forecast what's coming. Think Finanzguru or Finanzfluss Copilot, but on your own server.

> Status: milestone 1 (foundation) is done, milestone 2 (DKB via FinTS) is next; see [docs/ROADMAP.md](docs/ROADMAP.md). No bank connectors yet.

## Planned

- Accounts from many banks via pluggable connectors (FinTS, PSD2 providers, broker exports, browser bots)
- Automatic categorization of transactions
- Spending overviews and cash-flow forecasts
- Mobile-friendly web app (PWA), e.g. reachable over Tailscale
- Bring your own credentials, stored encrypted on your own machine

First connectors: DKB, Trade Republic, Scalable Capital.

## Development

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

The whole stack runs with `docker compose up --build -d`.

Tests and checks (from the repository root):

```sh
# backend (needs the db service; the tests use the ebbflow_test database)
(cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy . && uv run pytest)
# frontend
(cd frontend && pnpm lint && pnpm typecheck && pnpm test:unit)
# end to end: needs the full compose stack running and a one-time `pnpm exec playwright install chromium`
(cd frontend && pnpm test:e2e)
```

The e2e suite needs the full compose stack (`docker compose up --build -d --wait`) and no local
uvicorn on port 8010. It stops and restarts the compose `db` and `backend` containers while it runs.

The frontend's API types are generated from the backend's OpenAPI schema. After changing an
endpoint, regenerate and commit both files:

```sh
(cd backend && uv run python -m ebbflow.openapi_export ../frontend/openapi.json)
(cd frontend && pnpm gen:api)    # writes app/types/api.d.ts
```

CI fails when they are out of date.

Ebbflow has no login yet, so every published port is bound to `127.0.0.1` only. Keep it that way
until authentication exists (`scripts/check-compose-ports.sh` enforces it for the compose file).

## License

[AGPL-3.0](LICENSE)
