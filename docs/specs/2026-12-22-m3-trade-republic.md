# M3: Trade Republic connector

Status: in progress. Built after M4-M8a, on top of them.

## Goal

A Trade Republic login gives two accounts:

1. **Girokonto (cash account), the more important one:** every card payment with its merchant, transfers,
   interest, dividends, trades and savings plans as normal transactions, plus the balance. They are
   categorized, searched and forecast like those of any other bank.
2. **Depot:** the positions (name, ISIN, quantity, price, value, gain) and their total as balance.

Non-goals: orders or anything else that writes, price history, tax reports, documents, company and
child accounts, storing the PIN or the session.

## Approaches

- **`pytr` 0.4.10 as a dependency (chosen).** MIT, actively maintained. The API is private and changes;
  a community that follows it is worth more than less code. Used only for login and the websocket.
- Own client: about 200 lines, but every change by Trade Republic would be ours to find.
- CSV export of the app (works today through M8a): manual, no positions.

The API is unofficial. It can break at any time and may conflict with Trade Republic's terms; the
README says so.

## Login

- Fields: `phone` (stored, normalized to `+49...`; a leading `0` means Germany, `00` means `+`) and
  `pin` (secret, 4 digits, never stored).
- v2 web login (`use_v2_login=True`, no WAF token, no browser): the user confirms in the Trade Republic
  app through `challenge.await_approval`. Accounts with an authenticator app are asked for the code
  through `challenge.ask`, and the confirmation is polled afterwards too.
- One login attempt per sync, never an automatic retry: wrong PINs lock the account.
- pytr writes nothing to disk (`save_cookies=False`, credentials passed explicitly). Its loggers are
  silenced: they print server messages. Its class-level mutable state (`subscriptions`,
  `_previous_responses`, `_lock`) is replaced per instance, because syncs run in parallel threads.
- Errors become fixed texts; server texts, phone number and response bodies are never echoed.

## Girokonto

- Account `cash`, kind `current`, name "Trade Republic Girokonto". The external id is constant,
  so a missing field can never create a second account.
- New nullable column `account.iban`, filled from `cashAccount.iban` of the account settings and kept
  when a later answer lacks it. Own IBANs (for "transfer between own accounts") are the external ids
  plus this column, so DKB <-> Trade Republic transfers are neither income nor expense on either side.
- Source: `timelineTransactions`, newest first, paged by `cursors.after` until older than the window.
  The window is `min(since_for, today - 60 days)`: the ids are stable, and a card payment can stay
  pending for weeks before it counts.
- A row is stored when `status` is `EXECUTED`, it has an amount, and it moves cash. A wrong amount is
  worse than a late one:
  - **Saveback, share bonus and the private markets "1 % Bonus" are left out**: they are listed as
    negative amounts, but Trade Republic pays for them. Told by event type, or by subtitle/title where
    the event type is missing.
  - Left out because no money moves or it would be booked twice: `CARD_FAILED_TRANSACTION` (whatever
    its status), card verifications, pending or failed savings plan executions, created, cancelled,
    expired or rejected orders, IPO subscriptions created or cancelled.
  - `PRIVATE_MARKETS_ORDER_CREATED` is left out if its execution (same amount and subtitle, within 14
    days) is in the list as well. Without one it is held back for 14 days, since stored rows are never
    removed, and stored after that.
  - Pending payments are not stored; the sync result says how many there are.
- Mapping: `bank_id` = event id; booking date = timestamp in Europe/Berlin; amount through
  `Decimal(str(...))`; counterparty = title (merchant, person, security); purpose = subtitle unless it is
  only a status word ("Fertig", "Gesendet"), for transfers the reference; `raw` = the list item
  without the logo fields.
- Details (`timelineDetailV2`) are fetched only for transfers, for IBAN and reference. Malformed or masked
  IBANs are dropped. If a detail request fails (timeout or error reply), the transfer is stored without
  them. A lost connection fails the sync instead, so the transfer is not stored without IBAN for good.
- **Category hint:** new nullable column `transaction.category_hint` with a built-in category key. A security
  named "Amazon" must not count as shopping. Order: the user, the user's rules, own IBAN, hint, default
  rules. Hints: trades, savings plans, round up, private markets -> `savings`; interest and dividends ->
  `capital_income`; redemptions (Tilgung) -> `savings`; taxes on securities and tax corrections -> `taxes`;
  cash withdrawal -> `cash`; top-ups by card, direct debit, Apple/Google Pay -> `transfer`. Card payments and transfers get none.
- Balance: subscription `cash`, the EUR entry.

## Depot

- Account `depot`, kind `depot`, name "Trade Republic Depot", balance only.
- Positions from `compactPortfolioByType`, names and exchanges from `instrument`, price from `ticker` of the
  first exchange (`last.price`; bonds are quoted in percent, so divided by 100).
- New table `position`: account, isin, name, quantity `NUMERIC(20,8)`, average price and price
  `NUMERIC(18,6)` (price nullable), value `NUMERIC(14,2)` (nullable), as of. A sync replaces all positions of
  the account in one transaction. An empty depot is stored as empty.
- The depot balance is written only when every position has a price. Otherwise the old balance stays and
  the sync result names how many prices are missing. A timeout or error for one instrument or ticker
  stores that position without a price; a lost connection keeps the old positions.
- A failing depot never costs the Girokonto its data: the cash account is synced and committed first.
  A depot failure ends as a note in the sync result, not as a failed sync.
- `GET /api/positions` lists the positions of all accounts. Page "Depot": total value and gain, one table per
  account, sorted by value. Money and percentages come from the backend; the frontend does not compute.
- The demo bank gets a depot with invented securities.

## Robustness

Every request has a timeout. Unknown event types are stored when they carry an executed amount; the
account must add up. An unexpected answer shape gives "Trade Republic answered in an unexpected
format", never a partial, silent success. Paging stops at repeated cursors.

## Not verified before the first real login

Field names come from pytr's code and anonymized samples and from other open-source clients: status of fresh
card payments, `cashAccount.iban`, the shape of `cash`, whether declined card payments always carry
`CANCELED`. The user's first sync decides.
