# Milestone 6 – Forecasts

Status: built overnight on the maintainer's go-ahead without a review round; every call below is the
orchestrator's and open to be overturned.

## Intent

Know today what the account will look like at month end and in three months, and see all contracts
and other regular payments in one list.

## Goals

- Recurring payments (contracts, salary, rent) are found without setup; a wrong one can be dismissed.
- Projected balance for this month's end and the next three months, with the curve and the payments behind it.

## Non-goals

Cancelling contracts, notifications, manual planned payments, what-if scenarios, machine learning.

## Approaches

| | Approach | Trade-off | Decision |
|---|---|---|---|
| **A** | **Detect on each request from the stored transactions; store only dismissals** | Always current, no sync logic; recomputed each time (small data) | **Chosen** |
| B | Store detected contracts | Needed once contracts are editable; two truths to keep in sync | Later, if needed |
| C | Statistical forecasting | Hard to explain to the user | Rejected |

## Detection

- Transactions are grouped by account, counterparty key (milestone 4) and direction. Payment services
  (PayPal, …) are grouped by exact amount as well, because they stand for many merchants.
- Inside a group, similar amounts form a series (within 10 % or 1 unit of its previous booking), so two contracts with
  one insurer stay apart. If no series is regular and still active, the whole group is tried once (varying electricity bill).
- Intervals: weekly (gaps of 6–8 days, at least 4 bookings), monthly (25–36, 3), quarterly (80–100, 3),
  half-yearly (170–195, 2), yearly (350–380, 2). At least 80 % of the gaps, and the latest one, must fit.
  Weekly, half-yearly and yearly need similar amounts, otherwise ordinary shopping looks regular.
- Similar amounts alone are weak evidence at a shop with many purchases. Such a series only counts if its
  last two amounts are identical, or if it is at least half of what was booked with that counterparty
  in its time span. Cost: a subscription among many other purchases (Amazon Prime) disappears after a price
  change until the new price has repeated.
- A series is active until its next booking is overdue by more than a grace period
  (weekly 4 days, monthly 12, longer 30). Ended series are not shown.
- Expected amount: the latest one for similar amounts, else the median of the last three.
- Expected day: most common day of the month (clamped to short months); weekly: latest + 7 days.

## Forecast

- Covers accounts of kind `current` and `credit_card`: that is the money daily life runs on. Savings are not included.
- Start: today's balance of these accounts, as in milestone 5.
- Each day adds the recurring payments due that day. Overdue ones within the grace period count as due today.
  Today's point is the real balance, so payments due today reach the curve tomorrow.
- Everyday spending: from the last 90 days, all expense-side bookings (milestone 5) not part of an
  active series, as three 30-day blocks; the median block divided by 30 is spent every day from tomorrow on. The median
  keeps a one-off purchase from ruining the forecast. With less than 90 days of history only full blocks count;
  with less than 30 days there is no everyday spending and the page says the forecast is incomplete.
- Money between covered accounts (category `card_settlement`, or counterparty IBAN of a covered account)
  is left out; a regular transfer to savings is counted, because it leaves these accounts.

## Data model (migration 0004)

`recurring_dismissal`: id, account_id (cascade), counterparty_key, direction (`in`, `out`), interval;
unique over all four. A dismissed series counts as everyday spending. Two contracts of the same
counterparty, direction and interval are dismissed together (accepted).

## API

- `GET /api/recurring`: `items: [{account_id, counterparty_key, name, direction, interval, amount, currency, monthly_amount,
  next_date, last_date, count, category_id, dismissed}]`; dismissed ones are listed so they can be restored
- `PUT /api/recurring/dismissal` `{account_id, counterparty_key, direction, interval, dismissed}` → 204
- `GET /api/forecast`: `{currency, other_currencies, start_balance, everyday_per_day, enough_history,
  points: [{date, balance}], month_ends: [{month, balance}], upcoming: [{date, name, amount, account_id}]}`;
  from today to the end of the third month after this one; 4 month ends

## Interface

- **Forecast** (new page): four month-end balances, the curve with the zero line when it is crossed, a
  warning when the balance falls below zero, upcoming payments of the next 30 days, how it is calculated.
- **Contracts** (new page): regular expenses and income with interval, amount, amount per month, next date;
  totals per month; dismiss and restore.
- The overview shows the projected balance at month end.
