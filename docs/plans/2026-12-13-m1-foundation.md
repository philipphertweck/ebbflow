# Milestone 1: Foundation – Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task (the orchestrator spawns a `developer` subagent per task, see CLAUDE.md). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Backend, frontend and Postgres start with one `docker compose up`; the frontend shows whether backend and database are up; lint, type checks and tests run in CI.

**Architecture:** FastAPI app in `backend/` with pydantic-settings config, SQLAlchemy engine and an empty Alembic baseline. Nuxt 4 app in `frontend/` that reaches the backend through its own server route (same origin, no CORS) and uses API types generated from the backend's OpenAPI schema. Compose wires both to Postgres, all ports on `127.0.0.1`.

**Tech Stack:** Python 3.13, uv, FastAPI, SQLAlchemy 2, psycopg 3, Alembic, pydantic-settings, pytest, ruff, mypy · Node 22, pnpm, Nuxt 4, Nuxt UI, openapi-typescript, Vitest, Playwright, @nuxt/eslint · PostgreSQL 17 · GitHub Actions.

**Spec:** [docs/specs/2026-12-13-ebbflow-design.md](../specs/2026-12-13-ebbflow-design.md)

## Global Constraints

- Python 3.13, PostgreSQL 17, Nuxt 4.
- All compose port bindings start with `127.0.0.1:`; nothing binds `0.0.0.0` (no login until milestone 7). Postgres is published on host port 5442 and the backend on host port 8010 (5432 and 8000 are often taken by other local projects); the frontend stays on 3000. Local dev runs the backend with `--port 8010`.
- Backend runs as one worker process (`uvicorn --workers 1`).
- Config comes from environment variables with prefix `EBBFLOW_`.
- Frontend API types are generated from the backend's OpenAPI schema, never written by hand.
- Tests use a real Postgres; each test runs in a transaction that is rolled back; Alembic migrates the test database once per session.
- No credentials or personal data in code, fixtures or logs.
- Nothing from milestone 2+ (connectors, tables for accounts/transactions) in this milestone.

## Review Focus

1. **Database down** while the backend runs: `GET /api/health` must answer `503` with `database: "unreachable"` within a few seconds, not hang or 500. → Task 1 test `test_health_reports_unreachable_database`.
2. **Backend down** while the frontend runs: the page must show "Backend is not reachable", not a blank page or a Nuxt error screen. → Task 3 tests (`healthLabel(null)` and the proxy returning 502).
3. **A port accidentally bound to all interfaces**: CI must fail if any compose port mapping does not start with `127.0.0.1:`. → Task 4 `scripts/check-compose-ports.sh`.
4. **Fresh database on first start**: the backend container must apply migrations before serving. → Task 4 e2e runs against a fresh volume.
5. **Generated API types out of date** after a backend change: CI must fail. → Task 5 drift check.

## File Structure

```
backend/
  pyproject.toml, uv.lock, Dockerfile, alembic.ini
  ebbflow/__init__.py
  ebbflow/config.py          Settings, get_settings()
  ebbflow/db.py              make_engine(), get_engine(), get_session()
  ebbflow/api/__init__.py
  ebbflow/api/health.py      router: GET /api/health
  ebbflow/main.py            create_app(), app
  ebbflow/openapi_export.py  python -m ebbflow.openapi_export <path>
  migrations/env.py, migrations/script.py.mako, migrations/versions/0001_baseline.py
  tests/conftest.py          migrated test DB, rollback-per-test session, app client
  tests/test_health.py, tests/test_db_harness.py
frontend/
  package.json, pnpm-lock.yaml, nuxt.config.ts, eslint.config.mjs, vitest.config.ts, playwright.config.ts, Dockerfile
  openapi.json               exported backend schema (committed)
  app/app.vue, app/pages/index.vue
  app/types/api.d.ts         generated
  app/utils/health.ts        healthLabel()
  server/api/[...path].ts    proxy to backend
  tests/unit/health.test.ts, tests/e2e/health.spec.ts
docker/postgres/init.sql     creates ebbflow_test database
docker-compose.yml
scripts/check-compose-ports.sh
.github/workflows/ci.yml
README.md                    "Development" section
docs/ROADMAP.md              status of milestone 1
```

---

### Task 1: Backend app, config and health endpoint

**Files:**
- Create: `backend/pyproject.toml`, `backend/ebbflow/__init__.py`, `backend/ebbflow/config.py`, `backend/ebbflow/db.py`, `backend/ebbflow/api/__init__.py`, `backend/ebbflow/api/health.py`, `backend/ebbflow/main.py`, `backend/tests/test_health.py`, `docker-compose.yml` (only the `db` service for now), `docker/postgres/init.sql`

**Interfaces:**
- Produces:
  - `ebbflow.config.Settings(BaseSettings)` with `env_prefix="EBBFLOW_"`: `database_url: str = "postgresql+psycopg://ebbflow:ebbflow@127.0.0.1:5442/ebbflow"`, `enable_demo_connector: bool = False`
  - `ebbflow.config.get_settings() -> Settings` (cached)
  - `ebbflow.db.make_engine(url: str) -> Engine` (sets `connect_args={"connect_timeout": 2}`, `pool_pre_ping=True`)
  - `ebbflow.db.get_engine() -> Engine` (cached, from settings)
  - `ebbflow.db.get_session() -> Iterator[Session]` (FastAPI dependency)
  - `ebbflow.api.health.HealthResponse(BaseModel)`: `status: Literal["ok", "degraded"]`, `database: Literal["ok", "unreachable"]`
  - `GET /api/health` → 200 `{"status": "ok", "database": "ok"}` or 503 `{"status": "degraded", "database": "unreachable"}`; response model `HealthResponse` for both
  - `ebbflow.main.create_app() -> FastAPI`, `ebbflow.main.app`

- [ ] **Step 1:** `uv init` the backend project (Python 3.13); dependencies `fastapi`, `uvicorn[standard]`, `sqlalchemy>=2`, `psycopg[binary]>=3`, `alembic`, `pydantic-settings`; dev group `pytest`, `httpx`, `ruff`, `mypy`. Configure ruff (line length 100) and mypy (`strict = true`, pydantic plugin) in `pyproject.toml`.
- [ ] **Step 2:** Add the `db` service to `docker-compose.yml`: `postgres:17`, user/password/db `ebbflow`, port `127.0.0.1:5442:5432`, named volume, healthcheck `pg_isready`, and mount `docker/postgres/init.sql` (`CREATE DATABASE ebbflow_test;`) into `/docker-entrypoint-initdb.d/`. Start it: `docker compose up -d db`.
- [ ] **Step 3: Write the failing tests** in `backend/tests/test_health.py`:

```python
def test_health_ok(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok"}

def test_health_reports_unreachable_database(client_with_dead_db):
    r = client_with_dead_db.get("/api/health")
    assert r.status_code == 503
    assert r.json() == {"status": "degraded", "database": "unreachable"}
```

  Fixtures (local to this file for now; Task 2 moves `client` into `conftest.py`): `client` = `TestClient(create_app())`; `client_with_dead_db` overrides `get_engine` with `make_engine("postgresql+psycopg://x:x@127.0.0.1:1/x")`.
- [ ] **Step 4:** Run `uv run pytest -v` → both FAIL (no app).
- [ ] **Step 5:** Implement config, db, health router (runs `SELECT 1` through `get_engine()`; any `SQLAlchemyError` → 503 body above) and `create_app()`.
- [ ] **Step 6:** Run `uv run pytest -v` → PASS; `uv run ruff check . && uv run ruff format --check . && uv run mypy ebbflow` → clean.
- [ ] **Step 7:** Commit `feat(backend): app skeleton with health endpoint`.

### Task 2: Alembic baseline and test database harness

**Files:**
- Create: `backend/alembic.ini`, `backend/migrations/env.py`, `backend/migrations/script.py.mako`, `backend/migrations/versions/0001_baseline.py`, `backend/tests/conftest.py`, `backend/tests/test_db_harness.py`
- Modify: `backend/tests/test_health.py` (use shared `client` fixture)

**Interfaces:**
- Consumes: `get_settings()`, `make_engine()`, `get_engine()`, `get_session()`, `create_app()` from Task 1
- Produces (pytest fixtures in `conftest.py`):
  - `test_database_url` (session): from `EBBFLOW_TEST_DATABASE_URL`, default `postgresql+psycopg://ebbflow:ebbflow@127.0.0.1:5442/ebbflow_test`
  - `migrated_engine` (session): engine on the test DB after `alembic upgrade head`
  - `db_session` (function): `Session` bound to a connection whose outer transaction is rolled back after the test (`join_transaction_mode="create_savepoint"`)
  - `client` (function): `TestClient` with `get_session` overridden to yield `db_session` and `get_engine` overridden to `migrated_engine`
- Alembic reads the URL from `get_settings().database_url` (env.py), so `alembic upgrade head` works locally, in CI and in the container. Revision ids are short names (`0001_baseline`).

- [ ] **Step 1: Write the failing tests** in `backend/tests/test_db_harness.py`:

```python
def test_migrations_applied(db_session):
    version = db_session.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert version == "0001_baseline"

def test_writes_are_rolled_back_part1(db_session):
    db_session.execute(text("CREATE TABLE harness_probe (id int)"))
    db_session.execute(text("INSERT INTO harness_probe VALUES (1)"))

def test_writes_are_rolled_back_part2(db_session):
    exists = db_session.execute(text("SELECT to_regclass('harness_probe')")).scalar_one()
    assert exists is None
```

- [ ] **Step 2:** Run `uv run pytest tests/test_db_harness.py -v` → FAIL (fixtures missing).
- [ ] **Step 3:** `alembic init migrations`, wire `env.py` to settings, add empty baseline revision `0001_baseline`, write `conftest.py`.
- [ ] **Step 4:** Run `uv run pytest -v` → all PASS, run twice in a row to prove isolation.
- [ ] **Step 5:** Commit `feat(backend): alembic baseline and rollback test harness`.

### Task 3: Frontend app with backend proxy and health page

**Files:**
- Create: `backend/ebbflow/openapi_export.py`, `frontend/` Nuxt 4 project (`package.json`, `nuxt.config.ts`, `eslint.config.mjs`, `vitest.config.ts`, `app/app.vue`, `app/pages/index.vue`, `app/utils/health.ts`, `server/api/[...path].ts`, `tests/unit/health.test.ts`), `frontend/openapi.json`, `frontend/app/types/api.d.ts`

**Interfaces:**
- Consumes: `create_app()` (for the OpenAPI export), `GET /api/health` contract from Task 1
- Produces:
  - `python -m ebbflow.openapi_export <path>` writes `create_app().openapi()` as pretty JSON (sorted keys, trailing newline)
  - `pnpm gen:api` = `openapi-typescript openapi.json -o app/types/api.d.ts`; `HealthResponse` type = `components["schemas"]["HealthResponse"]`
  - `runtimeConfig.backendUrl` (env `NUXT_BACKEND_URL`, default `http://127.0.0.1:8010`)
  - `server/api/[...path].ts`: forwards `/api/**` to `${backendUrl}/api/**` (`proxyRequest`); if the backend is unreachable, responds 502
  - `healthLabel(health: HealthResponse | null): { tone: "success" | "warning" | "error"; text: string }`
  - `frontend/package.json` scripts: `dev`, `build`, `lint`, `typecheck`, `test:unit`, `test:e2e`, `gen:api`

- [ ] **Step 1:** Create the Nuxt 4 app with pnpm, add `@nuxt/ui`, `@nuxt/eslint`, `vitest`, `@nuxt/test-utils`, `openapi-typescript`, `@playwright/test`. Export the schema (`cd backend && uv run python -m ebbflow.openapi_export ../frontend/openapi.json`) and run `pnpm gen:api`.
- [ ] **Step 2: Write the failing test** `frontend/tests/unit/health.test.ts`:

```ts
expect(healthLabel({ status: "ok", database: "ok" }))
  .toEqual({ tone: "success", text: "Backend and database are running" })
expect(healthLabel({ status: "degraded", database: "unreachable" }))
  .toEqual({ tone: "warning", text: "Backend is running, database is unreachable" })
expect(healthLabel(null))
  .toEqual({ tone: "error", text: "Backend is not reachable" })
```

- [ ] **Step 3:** Run `pnpm test:unit` → FAIL.
- [ ] **Step 4:** Implement `healthLabel`, the proxy route, and `index.vue`: title "Ebbflow", fetches `/api/health` (a 503 body still counts as a `HealthResponse`; network error or 502 → `null`) and shows `healthLabel` as a Nuxt UI alert with the tone as color.
- [ ] **Step 5:** Run `pnpm test:unit && pnpm lint && pnpm typecheck` → clean. Manually: backend running → page says "Backend and database are running"; backend stopped → "Backend is not reachable".
- [ ] **Step 6:** Commit `feat(frontend): nuxt app with health status`.

### Task 4: Containers, compose stack and e2e test

**Files:**
- Create: `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/playwright.config.ts`, `frontend/tests/e2e/health.spec.ts`, `scripts/check-compose-ports.sh`
- Modify: `docker-compose.yml` (add `backend` and `frontend`)

**Interfaces:**
- Consumes: everything above
- Produces: `docker compose up --build` serves the frontend on `http://127.0.0.1:3000` and the backend on `http://127.0.0.1:8010` (compose `127.0.0.1:8010:8000`; inside the compose network the backend stays on port 8000)
  - `backend` image: uv-based, runs `alembic upgrade head && uvicorn ebbflow.main:app --host 0.0.0.0 --port 8000 --workers 1` (0.0.0.0 inside the container only; the host binding is 127.0.0.1); env `EBBFLOW_DATABASE_URL` points at `db`; `depends_on: db: condition: service_healthy`
  - `frontend` image: multi-stage Nuxt build, `node .output/server/index.mjs`, env `NUXT_BACKEND_URL=http://backend:8000`
  - `scripts/check-compose-ports.sh`: exits 1 and names the offending line if any port mapping in `docker-compose.yml` does not start with `127.0.0.1:`

- [ ] **Step 1: Write the failing e2e test** `frontend/tests/e2e/health.spec.ts`: open `/`, expect text "Backend and database are running". `playwright.config.ts` uses `baseURL` from `E2E_BASE_URL` (default `http://127.0.0.1:3000`) and does not start servers itself.
- [ ] **Step 2:** `docker compose down -v && docker compose up --build -d` → fails (no images).
- [ ] **Step 3:** Write both Dockerfiles and the compose services.
- [ ] **Step 4:** `docker compose down -v && docker compose up --build -d`, wait for `curl -fs http://127.0.0.1:8010/api/health`, then `pnpm test:e2e` → PASS (fresh volume proves migrations run on start).
- [ ] **Step 5:** Write `check-compose-ports.sh`; verify it passes on the real file and fails on a temp copy with `"5432:5432"`.
- [ ] **Step 6:** Commit `feat: compose stack, containers and e2e test`.

### Task 5: CI, developer docs and roadmap

**Files:**
- Create: `.github/workflows/ci.yml`
- Modify: `README.md` (add "Development"), `docs/ROADMAP.md` (milestone 1 → done)

**Interfaces:**
- Consumes: all commands defined above

- [ ] **Step 1:** `ci.yml`, on push and pull_request, jobs:
  - `backend`: Postgres 17 service (`POSTGRES_DB=ebbflow_test`, user/password `ebbflow`), `astral-sh/setup-uv`, `uv sync`, ruff check, ruff format --check, mypy, pytest
  - `frontend`: pnpm + Node 22, `pnpm install --frozen-lockfile`, lint, typecheck, test:unit
  - `api-types`: export the schema and run `pnpm gen:api`, then `git diff --exit-code frontend/openapi.json frontend/app/types/api.d.ts` (fails when types are stale)
  - `e2e`: `scripts/check-compose-ports.sh`, `docker compose up --build -d`, wait for health, install Playwright Chromium, `pnpm test:e2e`, `docker compose logs` on failure
- [ ] **Step 2:** README "Development": prerequisites (Docker, uv, pnpm, Node 22), `docker compose up -d db`, backend `uv run uvicorn ebbflow.main:app --reload`, frontend `pnpm dev`, how to run each test suite, how to regenerate API types, and that Ebbflow binds to localhost only until it has a login.
- [ ] **Step 3:** Push a branch, open a PR, confirm all four CI jobs pass. Break the API types on purpose once (edit `api.d.ts`) to see `api-types` fail, then revert.
- [ ] **Step 4:** Set milestone 1 to `done` in `docs/ROADMAP.md`, commit `docs: milestone 1 done`.
