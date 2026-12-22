# Ebbflow

**Open-source personal finance you host yourself.**

Ebbflow aims to pull in your bank and broker accounts, categorize your spending, show where your
money goes and forecast what's coming. Think Finanzguru or Finanzfluss Copilot, but on your own server.

> Status: milestone 1 (foundation) is done, milestone 2 (DKB via FinTS) is in progress: the connector works against a demo bank, the first real DKB sync is still outstanding. Milestone 3 (Trade Republic) is built, its first real sync is outstanding too. Milestones 4 (categorization), 5 (overviews), 6 (forecasts), 7 (login, phone), the CSV import of milestone 8, and 9 to 12 (budgets, more import formats, working with transactions, depot history and capital income) are built; see [docs/ROADMAP.md](docs/ROADMAP.md).

## Planned

- Accounts from many banks via pluggable connectors (FinTS, PSD2 providers, broker exports, browser bots)
- Bring your own credentials, stored encrypted on your own machine

Connectors: DKB and [Trade Republic](#connecting-trade-republic); Scalable Capital is planned. Until
a bank has one, you can [import its files](#importing-a-file) (CSV, camt, MT940, OFX).

## First start

Start the stack with `docker compose up --build -d` and open http://127.0.0.1:3000. On the first
visit Ebbflow asks you to set a password (at least 10 characters). It protects the whole
installation: without a login nothing but the health check is readable. Whoever opens the page
first sets it, so do this before you make Ebbflow reachable from anywhere else.

A login lasts until 30 days without use. You can change the password under **Profil** (Profile) in
the top right, which logs out all other devices. After 5 wrong passwords in a row, logins are
refused for a while.

**Forgotten the password?** Remove it on the machine that runs Ebbflow; the next visit sets a new
one. All sessions end, your bank data stays.

```sh
docker compose exec backend python -m ebbflow.reset_password
```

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

The whole stack runs with `docker compose up --build -d`. In development, reset a forgotten
password with `(cd backend && uv run python -m ebbflow.reset_password)`.

Tests and checks (from the repository root):

```sh
# backend (needs the db service; the tests use the ebbflow_test database)
(cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy . && uv run pytest)
# frontend
(cd frontend && pnpm lint && pnpm typecheck && pnpm test:unit)
# end to end: needs the full compose stack running and a one-time `pnpm exec playwright install chromium`
(cd frontend && pnpm test:e2e)
```

The e2e suite needs the full compose stack with the demo bank switched on
(`EBBFLOW_ENABLE_DEMO_CONNECTOR=true docker compose up --build -d --wait`) and no local uvicorn on
port 8010. It stops and restarts the compose `db` and `backend` containers while it runs.
Export the same variable in the shell that runs `pnpm test:e2e` (or put it in `.env`, which compose reads too): the suite restarts the backend through
`docker compose`, which would otherwise bring it back with the demo bank off. `pnpm test:e2e` also
writes demo connections, accounts and transactions into the running stack's database, so run it
against a dev stack, not one that holds your real bank data. On a fresh database it sets the
password `ebbflow-e2e-password`; if the stack already has another one, pass it as `E2E_PASSWORD`
(the tests never reset it).

The frontend's API types are generated from the backend's OpenAPI schema. After changing an
endpoint, regenerate and commit both files:

```sh
(cd backend && uv run python -m ebbflow.openapi_export ../frontend/openapi.json)
(cd frontend && pnpm gen:api)    # writes app/types/api.d.ts
```

CI fails when they are out of date.

Every published port is bound to `127.0.0.1` only, and `scripts/check-compose-ports.sh` enforces
that for the compose file. To reach Ebbflow from another device, see [On your phone](#on-your-phone).

## Language

The interface is available in German (default) and English. On the first visit the browser's
language decides; the switcher in the top right overrides it and is remembered in a cookie.
The detected language is stored in that cookie too; the switcher changes it.

## Overview

The start page shows your total balance over the last 3 or 12 months, income and expenses per month
and the spending per category of a chosen month; a category opens its transactions. It also shows the
expected balance at month end. The backend
status is on **Status**.

- **What counts as spending.** Categories of the kind "expense" (refunds in them reduce the total) and
  uncategorized outgoing payments. Income works the same way. Transfers and saving count as neither.
- **Early balances are estimated.** The curve is rolled back from the latest balance through the
  transactions. Before an account's first transaction (or balance) its balance is held constant; the
  page says from which date on the curve is complete.
- **One currency per view.** EUR if any account has it, otherwise the first by name. There is no
  conversion; the page names the currencies it leaves out.

## Forecast and contracts

**Verträge** (Contracts) lists contracts and other regular payments such as salary, rent or
subscriptions, detected from your transactions without any setup. **Prognose** (Forecast) shows the
expected balance at the end of this month and of the next three, the curve, the payments due in the
next 30 days and the first day the balance would fall below zero.

- **What is detected.** Payments from or to the same counterparty that repeat weekly (at least 4
  times), monthly or quarterly (3 times), half-yearly or yearly (twice). Weekly, half-yearly and
  yearly ones need similar amounts. A series that is clearly overdue counts as ended. "Not a
  contract" dismisses a wrong one; you can restore it.
- **How the forecast is calculated.** Today's balance of your current accounts and credit cards, plus
  the regular payments on their expected days, minus everyday spending per day: the median of your
  other expenses in the last three 30-day blocks. Money moved between these accounts is left out.
- **Limits.** Savings accounts are not included. With less than 30 days of transactions there is no
  everyday spending. One-off payments and planned changes are unknown to it. Two contracts with the
  same counterparty, direction and interval are dismissed together. A subscription at a shop where you
  also buy other things can disappear after a price change until the new price has repeated.

## Budgets and savings goals

On **Budgets** you set a monthly amount per expense category and see what is spent and left in any of
the last 12 months. The overview shows the budgets closest to their limit. A budget is valid for every
month, so changing it also changes how past months look. Refunds lower the spending.

A savings goal has a target and, if you like, a date; Ebbflow then shows how much is needed per month.
What is saved is either the balance of a linked account (one goal per account) or an amount you enter.

## Categories

Every transaction gets a category by itself: from your own rules, from transfers between your own
accounts and from built-in patterns for common German merchants and booking terms. To correct one,
click its category on **Buchungen** (Transactions). "Always for …" (on by default) applies your
choice to all transactions of that counterparty, past and future; "Automatic" hands the transaction
back to the rules. Payment services such as PayPal stand for many merchants, so no such rule can be
learned for them. On **Kategorien** (Categories) you can add your own categories and text rules,
rename categories and delete rules.

The same dialog holds a note and tags; both can be searched or filtered on the page. **Aufteilen**
(Split) spreads one payment over several categories, and the overview and budgets then use the parts.
Contracts and the forecast keep looking at the whole payment.

Missing a merchant? Contributions to the default rules in
[backend/ebbflow/default_rules.py](backend/ebbflow/default_rules.py) are welcome.

## On your phone

[Tailscale](https://tailscale.com) reaches your machine from your own devices, with HTTPS, without
opening a port. With Tailscale installed on the machine and on the phone:

1. Set your Ebbflow password (see [First start](#first-start)).
2. Publish the app inside your tailnet. The command differs between Tailscale versions, so check
   `tailscale serve --help` for yours:

   ```sh
   tailscale serve --bg 3000   # https://<machine>.<tailnet>.ts.net -> 127.0.0.1:3000
   ```

3. Tell Ebbflow that name, in a `.env` file next to `docker-compose.yml`, and restart with
   `docker compose up -d`:

   ```sh
   EBBFLOW_ALLOWED_HOSTS=localhost,127.0.0.1,backend,<machine>.<tailnet>.ts.net
   NUXT_ALLOWED_HOSTS=localhost,127.0.0.1,<machine>.<tailnet>.ts.net
   EBBFLOW_COOKIE_SECURE=true
   ```

   With `EBBFLOW_COOKIE_SECURE=true` the session cookie is only sent over HTTPS, so logging in on
   plain `http://127.0.0.1:3000` may stop working in some browsers. Use the `ts.net` address then.
4. Open `https://<machine>.<tailnet>.ts.net` on the phone, log in and choose **Add to Home Screen**
   (iOS: share menu; Android: browser menu). Ebbflow then opens like an app. It needs the
   connection to your machine: nothing is stored for offline use.

Leave the ports bound to `127.0.0.1`; `tailscale serve` does not need more. Do **not** use
`tailscale funnel`: it publishes the app to the whole internet, which Ebbflow is not built for.

## Connecting a bank

Open the app on http://127.0.0.1:3000, go to **Verbindungen** (Connections), choose **Bank verbinden** (Connect a bank) and pick DKB.
Enter your login name once; the PIN is asked for on every sync and never stored. Then press **Synchronisieren** (Sync).

- **FinTS product number.** DKB only talks to registered FinTS products. Put your product number in
  a `.env` file next to `docker-compose.yml` (it is git-ignored, never commit it):
  `EBBFLOW_FINTS_PRODUCT_ID=<your product number>`. Without it a DKB sync fails with a clear message.
- **Approvals.** Each sync needs two approvals in the DKB app (login and transactions). Approve each
  within 5 minutes, otherwise the sync stops and you can start it again. The dialog resumes if you
  reload the page.
- **Accounts.** Giro, credit card, Tagesgeld and Festgeld should appear on **Konten** (Accounts). Festgeld may
  show as "balance only" when the bank offers no transactions for it. You can rename an account and
  set its kind (a kind you set is kept on later syncs). Re-syncing never creates duplicate transactions.
- **Deleting.** A connection can be deleted on **Verbindungen** (Connections). This removes its accounts and
  transactions from Ebbflow, not anything at the bank.
- **Demo bank.** To try Ebbflow without a bank, start the stack with
  `EBBFLOW_ENABLE_DEMO_CONNECTOR=true docker compose up --build -d` (or put it in `.env`). The demo
  bank accepts any PIN except `0000` (wrong PIN), approves itself after 3 seconds and takes any
  6 digits as the TAN.

### Opening Ebbflow under another name

Backend and frontend only answer to known host names. To open Ebbflow under another name (a LAN
name or IP), add that name to both, in `.env`:

```sh
EBBFLOW_ALLOWED_HOSTS=localhost,127.0.0.1,backend,my-host   # backend; keep `127.0.0.1` (healthcheck) and `backend` (proxy)
NUXT_ALLOWED_HOSTS=localhost,127.0.0.1,my-host              # frontend
```

For anything but the Tailscale setup above you also have to publish the ports beyond `127.0.0.1`
yourself. Without HTTPS the password and your data then cross the network readably, so this is not
recommended. Why the name checks: without them a website you visit could reach your local Ebbflow
through your browser (DNS rebinding).

## Connecting Trade Republic

Ebbflow reads two accounts from one Trade Republic login:

- **Trade Republic Girokonto:** card payments with their merchant, transfers, interest, dividends,
  trades and savings plans as normal transactions, plus the balance.
- **Trade Republic Depot:** your positions with quantity, average price, price, value and gain, on
  the **Depot** (Portfolio) page.

Trade Republic has no official interface for this. Ebbflow uses the unofficial API of its app through
[pytr](https://github.com/pytr-org/pytr). It can break at any time, and using it may conflict with
Trade Republic's terms. You use it at your own risk. Ebbflow only reads: no orders, no payments.

**Log in.** On **Verbindungen** (Connections) choose **Bank verbinden** (Connect a bank), pick Trade
Republic and enter the phone number of your account, for example `+49 170 1234567` (`0170 1234567`
is read as a German number, `00` as `+`). Then press **Synchronisieren** (Sync), enter your 4-digit
PIN and confirm the login in the Trade Republic app. If your account uses an authenticator app,
Ebbflow asks for its code first.

- **The PIN is never stored.** You enter it on every sync.
- **One login attempt per sync**, never an automatic retry. Check the PIN before you try again:
  several wrong PINs can lock your Trade Republic account.
- **History.** The first sync reads one year of transactions, later ones about the last 60 days. Corrections by
  Trade Republic within that time are taken over; your notes, tags and categories stay. If the amount of a
  split transaction changes, the split is removed and the sync result says so.
- **Capital income.** The **Depot** page links to a yearly list of interest and dividends with the withheld tax,
  as Trade Republic states it. Realized gains are not included, and your yearly tax certificate is what counts.
  Transactions synced before this was built have no tax information; to get it for the last year, delete the
  connection and connect again (notes, tags, splits and your own category choices of its transactions are lost).
- **Depot value over time** is recorded with each sync, so the curve starts with your first one.
- **Pending card payments** are not included. They appear once Trade Republic has settled them, and
  the sync result says how many are pending.
- **Saveback and share bonus are left out.** Trade Republic lists them as money going out, but pays
  for them itself, so your account would not add up.
- **Depot.** If a price is missing, the depot balance keeps its old value and the sync result says
  so. A depot that cannot be read does not affect the Girokonto.

## Importing a file

Any bank or broker that exports your transactions works without a connector: as camt.052/053 (XML), MT940,
OFX/QFX or CSV. Ebbflow recognises the format from the content. On
**Verbindungen** (Connections) choose **Datei importieren** (Import file), pick the file and give the
account a label, type and currency. For CSV, Ebbflow guesses the columns, the date format and the decimal
mark; check them in the preview and correct what is wrong. Nothing is stored until you import, and
a single unreadable row stops the whole import and is named. For the next file use
**Datei importieren** (Import file) on that account: the columns are remembered and transactions you
already have are skipped.

- **One format per account.** Each format words transactions differently, so later files of an account need the
  format of the first. A file has to contain a single account; files of another IBAN are refused.
- **Balance.** camt, MT940 and OFX files usually contain it; you can correct it. CSV files rarely do. Enter it with the import; without one the account is
  missing from the total balance and the forecast.
- **Whole days only.** Duplicates are recognised per day, so export complete days. Use the same
  columns for later files of an account, or transactions can appear twice.
- **No bank presets yet.** You check the guessed columns yourself the first time.
- **Files.** At most 5 MB and 50,000 rows. CSV in UTF-8 or Windows-1252, not UTF-16. ZIP, Excel and PDF
  files are not supported.
- **Not on top of a connector.** Do not import data a connector already syncs: both word their texts
  differently, so every transaction would appear twice. An imported account is always an account of its own.

## License

[AGPL-3.0](LICENSE)
