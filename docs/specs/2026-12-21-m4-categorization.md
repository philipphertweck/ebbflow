# Milestone 4 – Categorization

Status: built overnight on the maintainer's go-ahead without a review round; every call below is the
orchestrator's and open to be overturned.

## Intent

Every transaction gets a category by itself, so milestone 5 can show where the money goes. When
Ebbflow is wrong, one correction fixes all transactions of that counterparty, past and future.

## Goals

- Default rules for common German merchants, shipped in the code so contributors can extend them.
- A correction can teach a rule ("always for this counterparty").
- Own categories and own text rules.

## Non-goals

Splitting one transaction, tags, AI categorization, budgets, sub-categories, sharing rules online.

## Approaches

| | Approach | Trade-off | Decision |
|---|---|---|---|
| A | Compute the category on every read | Nothing stored, but filters and sums cannot use SQL | Rejected |
| **B** | **Store category and its source on the transaction, recompute all automatic ones when rules change** | One extra pass over all rows; fine for one household | **Chosen** |
| C | Machine learning on corrections | Opaque, needs data | Rejected |

## Data model (migration 0003)

- `category`: id, key (unique, null for own categories), name (null = show the translated built-in
  name), kind (`expense`, `income`, `transfer`)
- `category_rule`: id, category_id (cascade), match (`counterparty`, `text`), pattern (normalized),
  created_at; unique `(match, pattern)`
- `transaction`: + category_id (null = uncategorized, `ON DELETE SET NULL`), + category_source
  (`user`, `rule`, `default`, null)

The migration seeds the built-in categories:

- expense: housing, utilities, groceries, dining, household, mobility, travel, shopping, health,
  insurance, telecom, entertainment, education, children, gifts, fees, taxes, cash, other_expense
- income: salary, benefits, capital_income, other_income
- transfer: transfer, card_settlement, savings

`transfer` kinds move money between own accounts and are never spending or income.

## Rules

Text is normalized: lower case, ä/ö/ü/ß → ae/oe/ue/ss, everything not alphanumeric → one space.
Patterns match whole words only ("dm" never matches "admin"). A counterparty key also drops words
that contain digits (branch numbers), unless nothing would remain.

First hit wins:

1. set by the user on this transaction (never touched by automation)
2. learned rule: counterparty key is equal
3. own text rule: longest pattern found in counterparty or purpose
4. counterparty IBAN is one of the user's own accounts → `transfer`
5. default rule: longest pattern found in the counterparty; if none, in the purpose. Income rules
   only apply to positive amounts; expense rules apply to both signs, so refunds reduce spending.

Payment services (PayPal, Klarna, …) stand for many merchants, so no counterparty rule can be
learned for them. Neither can one without a counterparty.

All automatic categories are recomputed after a sync stores transactions, when a rule or category
changes, and when the backend starts (new default rules reach old rows). The update never touches
rows with source `user`, also when both happen at the same time.

## API

- `GET /api/categories`; `POST` `{name, kind}`; `PATCH /{id}` `{name}` (null resets a built-in name;
  422 for own categories); `DELETE /{id}` (409 for built-ins; its transactions become automatic again)
- `GET /api/category-rules`; `POST` `{pattern, category_id}` (text rule; the same pattern again
  replaces the category; 422 when nothing is left after normalizing); `DELETE /{id}`
- `PUT /api/transactions/{id}/category` `{category_id, learn}` → `{others_updated}`. `category_id`
  null returns the transaction to automatic. `learn` on a transaction that cannot teach → 422.
- `GET /api/transactions`: items get `category_id`, `category_source`, `learnable`; new filters
  `category_id` and `uncategorized=true`.

## Interface

- **Transactions**: category column; a click opens a dialog with the category and, where possible, the
  checkbox "Always for {counterparty}" (on by default). Category filter incl. "Uncategorized".
- **Categories** (new page): own categories (add, rename, delete), built-ins (rename), rules (add
  text rule, delete).
- All texts in German and English.
