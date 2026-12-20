# Delete a connection

Status: approved 2026-12-20.

## Intent

Connections can be created but not removed. Demo and test connections pile up next to the real DKB
connection, and a connection the maintainer no longer wants keeps its accounts and transactions. A
connection and everything synced through it must be deletable from the interface.

## Behaviour

- **Connections page.** Every connection row has a **Löschen** / **Delete** button.
- **Confirmation.** The button opens a dialog:
  - Title: "Verbindung löschen" / "Delete connection".
  - Text: "Verbindung „{label}“ löschen? Alle Konten und Buchungen dieser Verbindung werden gelöscht.
    Das lässt sich nicht rückgängig machen." / "Delete the connection “{label}”? All accounts and
    transactions of this connection will be deleted. This cannot be undone."
  - Buttons: cancel, and a red **Löschen** / **Delete** that deletes.
  - Nothing is deleted before that button is pressed.
- **What goes.** The connection, its accounts, their transactions and balance snapshots, and its sync
  runs. The database already cascades all of these from the connection row.
- **While a sync runs** (running, or waiting for an approval or an answer), deletion is refused. The
  dialog then says: "Während einer Synchronisierung kann die Verbindung nicht gelöscht werden." /
  "The connection can't be deleted while a sync is running."
- **Any other failure** shows: "Die Verbindung konnte nicht gelöscht werden." / "The connection could
  not be deleted."
- After a deletion, the list refreshes. Accounts and Transactions no longer show the connection's data.
- **The bank is not touched.** Ebbflow only reads from banks; deleting removes local data only.

## API

- `DELETE /api/connections/{id}` → 204.
  - Unknown id → 404 `Unknown connection`.
  - A live sync for the connection → 409 `A sync is running for this connection`.
- The existing cross-origin protection applies unchanged: the request must carry
  `Content-Type: application/json` (the frontend sends `{}` as the body), and a cross-origin request
  gets 403.

## Approaches

- **Chosen: hard delete with a confirmation dialog.** The cascades exist, the data can be synced
  again from the bank, and the maintainer asked for the data to be gone.
- **Soft delete or a recycle bin:** keeps data the maintainer wants removed and adds state every query
  has to filter. Rejected.
- **Typing the name to confirm:** heavier than needed for a single-user app. Rejected.

## Non-goals

- Deleting single accounts or transactions.
- Undo, recycle bin, export before deletion.

## Anti-goals

- Deleting without the confirmation.
- A sync that keeps writing for a connection that was deleted under it.
