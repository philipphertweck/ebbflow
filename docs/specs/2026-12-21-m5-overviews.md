# Milestone 5 – Overviews

Status: built overnight on the maintainer's go-ahead without a review round; every call below is the
orchestrator's and open to be overturned.

## Intent

Open Ebbflow and see at a glance: how much do I have, what came in, what went out, and for what.

## Goals

- Start page with total balance over time, income and expenses per month, and spending per category
  for a chosen month. A category leads to its transactions.
- Transactions can be searched and limited to a date range.

## Non-goals

Budgets, portfolio performance, currency conversion, configurable dashboards, export.

## Approaches

| | Approach | Trade-off | Decision |
|---|---|---|---|
| **A** | **SQL sums per request, charts as own small SVG/CSS components** | No new dependency; three simple charts are little code | **Chosen** |
| B | Chart library | Tooltips and axes for free; heavy for three charts | Rejected for now |
| C | Pre-computed monthly tables | Fast at any size; must be kept in sync | Rejected: one household is small |

## Definitions

- **Expense side**: category kind `expense`, or uncategorized with a negative amount. Refunds in an
  expense category reduce it. **Income side**: kind `income`, or uncategorized and positive.
  Kind `transfer` counts as neither.
- Amounts are reported positive on both sides; `net = income - expenses`. A month belongs to the booking date.
- **Balance history**: an account's latest balance snapshot is rolled backwards (and forwards)
  through its transactions. Before its first transaction the balance is held constant, so the
  total does not jump when an account's history starts; the response says from which date on the
  curve is complete. An account without transactions uses its snapshots, the earliest one held
  constant before it. An account without any snapshot is left out.
- One currency per view: EUR if any account has it, otherwise the first by name. Other currencies are left
  out and named in the response, so the page can say so. There is no conversion.

## API

All three take an optional `account_id` (404 when unknown); `currency` and `other_currencies` are in each response.

- `GET /api/overview/months?months=12` (1–36): `months: [{month: "2026-12", income, expenses, net}]`,
  oldest first, the current month last, months without transactions as zeros
- `GET /api/overview/categories?month=2026-12`: `items: [{category_id, side, total, count}]`,
  largest first; `category_id` null = uncategorized; `side` is `expense` or `income`
- `GET /api/overview/balances?days=365` (7–1100): `points: [{date, balance}]`, one per day up to today;
  `complete_from`: date or null
- `GET /api/transactions` gets `date_from`, `date_to` (inclusive) and `q` (case-insensitive text in
  counterparty or purpose; `%` and `_` are plain characters)

## Interface

- `/` is the overview; the backend status moves to `/status`. When the backend or database is down, `/`
  says so instead of showing an empty overview. Without accounts it points to Connections.
- Top: total balance with its curve; income, expenses and net of the chosen month.
- Month bars (income/expenses, 12 months); a click chooses that month. Previous/next month buttons.
- Categories of that month as horizontal bars with amount and share; a click opens Transactions
  with category and month set. Transactions reads its filters from the URL.
- Charts work in light and dark mode, are not colour-only, and offer their numbers to screen readers.
