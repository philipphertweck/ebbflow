# Delete a Connection Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A connection and all its synced data can be deleted from the Connections page, after a confirmation.

**Architecture:** `SyncRuntime.delete(connection_id)` deletes the connection row under the runtime's lock, so it cannot race a sync start. The database cascades to accounts, transactions, balance snapshots and sync runs. `DELETE /api/connections/{id}` calls it. The frontend adds a Delete button per row and a confirmation dialog, with texts in `de.json` and `en.json`.

**Tech Stack:** FastAPI, SQLAlchemy 2, Postgres; Nuxt 4, Nuxt UI 4, `@nuxtjs/i18n`; pytest, Vitest, Playwright.

**Spec:** [docs/specs/2026-12-20-delete-connection.md](../specs/2026-12-20-delete-connection.md)

## Global Constraints

- `DELETE /api/connections/{id}` → 204; unknown id → 404 `Unknown connection`; live sync → 409 `A sync is running for this connection`.
- The cross-origin middleware in `backend/ebbflow/main.py` stays unchanged. The frontend sends `Content-Type: application/json` with body `{}`.
- Copy, verbatim:
  - Button and confirm: "Löschen" / "Delete"
  - Dialog title: "Verbindung löschen" / "Delete connection"
  - Dialog text: "Verbindung „{label}“ löschen? Alle Konten und Buchungen dieser Verbindung werden gelöscht. Das lässt sich nicht rückgängig machen." / "Delete the connection “{label}”? All accounts and transactions of this connection will be deleted. This cannot be undone."
  - Live sync: "Während einer Synchronisierung kann die Verbindung nicht gelöscht werden." / "The connection can't be deleted while a sync is running."
  - Other failure: "Die Verbindung konnte nicht gelöscht werden." / "The connection could not be deleted."
- Server texts are never passed through `t()`. The dialog shows its own translated text chosen by HTTP status.
- Frontend API types are regenerated (`backend/ebbflow/openapi_export.py` → `frontend/openapi.json` → `pnpm gen:api`), never edited by hand.
- No credentials, IBANs or real transaction data in code, fixtures or logs. Tests never contact a real bank.
- e2e runs need the demo bank for the whole run: `EBBFLOW_ENABLE_DEMO_CONNECTOR=true` exported in the shell that runs Playwright, because `health.spec.ts` restarts the backend through `docker compose`. Never read or edit `.env`. Delete only rows with `connector_id='demo'`.

## Review Focus

1. A sync waiting for a DKB approval (status `awaiting_approval`) or an answer (`awaiting_input`) counts as live: delete → 409, nothing deleted. → Task 1 test.
2. A delete and a sync start for the same connection at the same moment: either the delete wins and the start gets 404, or the start wins and the delete gets 409. Never a running sync without its connection. → Task 1 test via the runtime lock.
3. Deleting one connection leaves other connections' accounts and transactions untouched. → Task 1 test.
4. A connection whose last sync failed, or that never synced, can be deleted. → Task 1 test.
5. Cancelling the dialog deletes nothing; a 409 keeps the dialog open with the live-sync text. → Task 2 unit test (status → text) and e2e (cancel path).

---

### Task 1: Backend — delete a connection

**Files:**
- Modify: `backend/ebbflow/sync/runtime.py` (add `SyncRuntime.delete`)
- Modify: `backend/ebbflow/api/connections.py` (add the route)
- Modify: `frontend/openapi.json` (regenerated)
- Test: `backend/tests/test_sync_runtime.py`, `backend/tests/api/test_connections.py`, `backend/tests/api/test_security.py`

**Interfaces:**
- Produces: `SyncRuntime.delete(connection_id: int) -> None`. It raises `SyncAlreadyRunning` while a live run exists for the connection, and `LookupError` for an unknown id. HTTP: `DELETE /api/connections/{connection_id}` → 204 / 404 / 409.

- [ ] **Step 1: Write the failing tests**
  - `test_sync_runtime.py`:
    - `test_delete_removes_connection_and_all_its_data`: seed a connection with an account, transactions, a balance snapshot and a finished sync run. After `delete`, all those rows are gone. A second connection's rows are still there (Review Focus 3).
    - `test_delete_refused_while_awaiting_approval` / `..._awaiting_input`: use a fake connector that blocks in `await_approval` or `ask`. `delete` raises `SyncAlreadyRunning`, and the connection row still exists (Review Focus 1).
    - `test_delete_unknown_raises_lookup_error`.
    - `test_start_after_delete_raises_lookup_error` (Review Focus 2: the start path already checks under the same lock).
  - `api/test_connections.py`:
    - `test_delete_connection_204`: the connection is gone from `GET /api/connections`, and its accounts are gone from `GET /api/accounts`.
    - `test_delete_never_synced_and_failed_connection_204` (Review Focus 4).
    - `test_delete_unknown_404`: `detail == "Unknown connection"`.
    - `test_delete_live_sync_409`: `detail == "A sync is running for this connection"`.
  - `api/test_security.py`:
    - `test_cross_origin_delete_rejected` → 403.
    - `test_delete_without_json_content_type_rejected` → 415.
  - Each test sends `json={}` where the request should pass the middleware.

- [ ] **Step 2: Run them and see them fail**

  Run: `cd backend && uv run pytest tests/test_sync_runtime.py tests/api/test_connections.py tests/api/test_security.py -q` (use the project's usual runner if it differs). Expected: the new tests FAIL (405 or AttributeError).

- [ ] **Step 3: Implement**
  - `SyncRuntime.delete`: under `self._lock`, refuse if any `self._live` entry has this `connection_id`. Otherwise run `session.execute(delete(Connection).where(Connection.id == connection_id))`. A rowcount of 0 → `LookupError`. Commit.
  - Use a Core `delete`, not `session.delete(obj)`, so the database cascades do the work and the ORM does not load children.
  - Route `delete_connection(connection_id, runtime)` with `status_code=204`. Map `SyncAlreadyRunning` → 409 and `LookupError` → 404, using the exact detail texts above.
  - Regenerate `frontend/openapi.json` with the existing export script. `tests/test_openapi_export.py` must pass.

- [ ] **Step 4: Run the backend suite**

  Run: the full backend tests, lint and type check, as CI runs them (see `.github/workflows/ci.yml`). Expected: all green.

- [ ] **Step 5: Commit** `feat(backend): delete a connection with all its data`

### Task 2: Frontend — Delete button and confirmation dialog

**Files:**
- Create: `frontend/app/components/DeleteConnectionDialog.vue`
- Modify: `frontend/app/pages/connections.vue`, `frontend/app/utils/sync.ts`, `frontend/i18n/locales/de.json`, `frontend/i18n/locales/en.json`, `frontend/app/types/api.d.ts` (via `pnpm gen:api` only)
- Modify: `README.md` (one line under "Connecting a bank": a connection can be deleted on **Verbindungen** (Connections); this removes its accounts and transactions, not anything at the bank)
- Modify: `docs/ROADMAP.md` (new row: `| – | Delete connections | A connection and its data can be deleted after a confirmation | in progress: [spec](specs/2026-12-20-delete-connection.md), [plan](plans/2026-12-20-delete-connection.md) |`)
- Test: `frontend/tests/unit/sync.test.ts`, `frontend/tests/e2e/sync.spec.ts`

**Interfaces:**
- Consumes: `DELETE /api/connections/{id}` from Task 1 (204 / 404 / 409); `Translate` from `app/utils/i18n.ts`; `errorStatus` from the existing error utils.
- Produces: `deleteErrorText(t: Translate, status: number): string` in `app/utils/sync.ts`, next to `startErrorText`. Status 409 → `t('connections.deleteBusy')`, anything else → `t('connections.deleteFailed')`.
- Message keys (both files, values from Global Constraints): `connections.delete`, `connections.deleteTitle`, `connections.deleteText` (named param `label`), `connections.deleteBusy`, `connections.deleteFailed`. Reuse an existing cancel key if there is one; otherwise add `connections.cancel` ("Abbrechen" / "Cancel").

- [ ] **Step 1: Write the failing tests**
  - Unit `sync.test.ts`, `deleteErrorText`:
    - 409 → `'connections.deleteBusy'`;
    - 404 and 500 → `'connections.deleteFailed'` (with the fake `t` the suite already uses).
    - The key-parity test covers the new keys automatically.
  - e2e `sync.spec.ts`, appended as the last serial tests:
    - `delete: cancel keeps the connection`: open the dialog for the demo connection, check the title and the label in the text, cancel, and the connection is still listed.
    - `delete the demo connection: it and its accounts are gone`: confirm. The row disappears from Connections, and **Accounts** no longer lists the demo accounts.
  - Use the en-US default the suite runs in. Locate the button by `data-testid="delete-<id>"` or by role and name within the row.

- [ ] **Step 2: Run the unit tests and see them fail.** Run: `cd frontend && pnpm test:unit`. Expected: FAIL on `deleteErrorText`.

- [ ] **Step 3: Implement**
  - Run `pnpm gen:api` after Task 1's `openapi.json`.
  - In each row on `connections.vue`, put a neutral/red **Delete** button next to Sync. It opens `DeleteConnectionDialog` with the connection.
  - The dialog (`UModal`, same pattern as the other dialogs) shows the title, the text with `{label}`, Cancel, and a red Delete button.
  - On confirm it sends `$fetch(`/api/connections/${id}`, { method: 'DELETE', body: {} })`.
    - On success it emits `deleted`, and the page closes it and calls `refresh()`.
    - On failure it shows `deleteErrorText(t, errorStatus(e))` in a `UAlert` and stays open.
    - The confirm button shows loading while the request runs, so a double click sends one request.

- [ ] **Step 4: Verify**
  - Run: `pnpm test:unit && pnpm lint && pnpm typecheck`. Expected: green.
  - Then the e2e run with the demo bank:
    - `export EBBFLOW_ENABLE_DEMO_CONNECTOR=true; docker compose up -d --build --wait frontend backend; cd frontend && pnpm test:e2e`. Expected: all pass.
    - Afterwards: `docker compose exec -T db psql -U ebbflow -d ebbflow -c "delete from connection where connector_id='demo'"`.
    - Leave the backend as you found it, which now has the demo bank switched on through `.env`. Restart it with `docker compose up -d --wait backend` in a fresh shell, without the export.

- [ ] **Step 5: Commit** `feat(frontend): delete a connection from the Connections page`
