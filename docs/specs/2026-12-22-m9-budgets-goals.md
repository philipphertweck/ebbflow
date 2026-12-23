# Milestone 9 – Budgets and savings goals

Status: the maintainer asked to catch up quickly with comparable apps and left the details open; every call below is the
orchestrator's and open to be overturned.

## Intent

Know during the month whether spending stays within what was planned, and see how far a savings goal is.

## Goals

- One monthly budget per expense category, with spent and remaining for any month.
- Savings goals with a target amount, an optional date and the amount still needed per month.

## Non-goals

Yearly or weekly budgets, carrying unspent money over, different budgets per month, budgets per account, notifications.

## Approaches

| | Approach | Trade-off | Decision |
|---|---|---|---|
| **A** | **One amount per category, valid for every month; spending from the overview sums** | Changing a budget also changes how past months look | **Chosen** |
| B | Budgets with a validity period | Correct history; more to enter and to explain | Later, if missed |
| C | Envelope budgeting (every euro assigned) | Strict control; a different kind of app | Rejected |

## Definitions

- **Spent** is exactly the expense total of the category in the overview (`overview.category_totals`): same main currency,
  refunds reduce it, transfers do not count. It can be negative when refunds outweigh the expenses.
- **Remaining** = budget - spent; negative when over budget.
- **Saved** of a goal: the latest balance of its linked account, or the amount entered by hand. An account belongs to at most
  one goal, so its money is not counted twice. A goal whose account was deleted has no saved amount until one is entered.
- **Per month** = (target - saved) / months left, rounded up to the cent. Months left counts the calendar months from the current
  one through the one of the target date, at least 1. Null without a date, without a saved amount, when reached, or
  when the date has passed.

## Data model (migration 0007)

- `budget`: `id`, `category_id` (unique, FK, cascade), `amount` Money, check `amount > 0`
- `savings_goal`: `id`, `name` (100), `target` Money, check `target > 0`, `target_date` null, `account_id` null (unique, FK, set null),
  `saved` Money null (only used without an account, check `saved >= 0`), `currency` (3), `created_at`

The currency of a goal is that of its account, else the main currency when it is created.

## API

- `GET /api/budgets?month=2026-12` → `{currency, other_currencies, month, items: [{category_id, amount, spent, remaining}], amount, spent, remaining}`;
  the last three are the sums over the budgeted categories. Items by category id. The month defaults to the current one.
- `PUT /api/budgets/{category_id}` `{amount}` creates or changes; 404 unknown category, 422 not an expense category or amount not
  above 0 or more than two decimals. `DELETE` → 204, 404 without a budget.
- `GET /api/goals` → `[{id, name, target, target_date, account_id, account_name, currency, saved, percent, per_month, state}]`;
  `state`: `reached`, `overdue`, `open` or `unknown` (no saved amount). `percent` whole number 0–100, rounded down, null when unknown.
- `POST /api/goals`, `PUT /api/goals/{id}` with `{name, target, target_date?, account_id?, saved?}`: exactly one of `account_id` and
  `saved` (422 otherwise); 422 unknown account; 409 when the account already belongs to another goal. `DELETE` → 204.

## Interface

- New page **Budgets** (`/budgets`), in the menu after Overview. Month switch as on the overview. A bar per budget with
  spent, budget and remaining; over budget is said in words, not only by colour. The name leads to the transactions of that
  category and month. Add, change and remove a budget. Below: savings goals with progress, date, needed per month; add, change, delete
  (with confirmation).
- The overview shows a short budget block for the chosen month (sum plus the budgets that are over or closest to the limit, at most
  3) with a link to the page; nothing when there are no budgets.
