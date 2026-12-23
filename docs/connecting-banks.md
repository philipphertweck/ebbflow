# Connecting a bank

Ebbflow only reads. It cannot make payments or place orders.

- [DKB](#dkb)
- [Trade Republic](#trade-republic)
- Any other bank: [import its files](importing-files.md)

## DKB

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

## Trade Republic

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
