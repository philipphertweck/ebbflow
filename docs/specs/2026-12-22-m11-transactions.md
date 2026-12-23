# Milestone 11 – Working with transactions

Status: the maintainer asked to catch up quickly with comparable apps and left the details open; every call below is the
orchestrator's and open to be overturned.

## Intent

Add what the bank does not know: what a purchase was for, what belongs together, and that one supermarket receipt was
half groceries, half household.

## Goals

- A note and tags on any transaction, both searchable or filterable.
- Split a transaction over several categories; all category sums use the parts.
- Later corrections by Trade Republic (amount, day, texts) are taken over instead of being ignored.

## Non-goals

Editing or deleting bank transactions, renaming tags everywhere at once, tag reports, receipts as attachments, automatic splits by
rule, splits in the detection of contracts and in the forecast (both keep looking at the whole payment), removing a
booked transaction that Trade Republic cancels later.

## Approaches

| | Approach | Trade-off | Decision |
|---|---|---|---|
| **A** | **Split parts in an own table, the bank's row stays untouched** | Every sum by category has to read the parts | **Chosen** |
| B | Replace the row by several rows | Sums stay simple; duplicates detection and balance curve would break | Rejected |

Tags are a text array on the transaction, not an own table: nothing but their name is stored.

## Data model (migration 0008)

- `transaction.note` Text null, `transaction.tags` text[] not null default empty
- `transaction_split`: `id`, `transaction_id` (FK, cascade, index), `category_id` (FK, set null, null = uncategorized), `amount` Money

## Rules

- Parts: 2 to 20, each with the sign of the transaction, none zero, together exactly the transaction's amount.
- A split transaction has no category of its own in sums and filters: overview, budgets and the category filter use the parts. A part
  without a category counts as uncategorized. The category filter finds a transaction when any part matches and shows it once; its
  whole amount is shown. The row's own `category_id` stays as it is and counts again when the split is removed.
- `count` in the category totals counts transactions, not parts: two parts of one transaction in the same category are one.
- Tags: trimmed, at most 50 characters, at most 20 per transaction, unique ignoring case; an existing tag that differs only
  in case is reused in its known spelling. Notes: at most 1000 characters, empty = none.
- Note, tags and splits are the user's: no sync, import or rule changes them, with one exception: when a correction changes the amount,
  the parts no longer add up and the split is removed. The sync result says so with a count.
- **Corrections**: only for Trade Republic, whose events have a unique id. A row with a known id gets the new day, amount, currency, texts,
  hint and raw data; a changed day must not create a second row. The sync result names how many were corrected, only
  counting real changes. Rows of other connectors stay as they are, because their keys are partly made of the texts.

## API

- `TransactionOut` gets `note`, `tags` and `splits: [{category_id, amount}]` (empty = not split).
- `PATCH /api/transactions/{id}` `{note?, tags?}`: fields that are left out stay; returns the `TransactionOut`.
- `PUT /api/transactions/{id}/splits` `{parts: [{category_id, amount}]}`; an empty list removes the split; 422 when a rule above is broken or
  a category is unknown; returns the `TransactionOut`.
- `GET /api/transactions` gets `tag` (exact, ignoring case); `q` also searches notes. `GET /api/tags` → used tags, sorted.

## Interface

- The category button of a transaction opens one dialog "Transaction" with category, note, tags and "Split". While splitting, the rest still to
  assign is shown and Save is off until it is zero. The table shows tags and note below the purpose, and "Split" instead of
  the category.
- Transactions gets a tag filter when tags exist; it lives in the URL like the others.
