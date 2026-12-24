<div align="center">

<img src="frontend/public/icons/icon.svg" alt="" width="88">

# Ebbflow

**Your bank accounts, budgets and forecasts in one place, on your own server.**

[![CI](https://github.com/philipphertweck/ebbflow/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/philipphertweck/ebbflow/actions/workflows/ci.yml)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](LICENSE)

[Quick start](#quick-start) · [Banks](#supported-banks) · [Documentation](#documentation) · [Roadmap](docs/ROADMAP.md) · [Contributing](CONTRIBUTING.md)

</div>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/overview-dark.png">
  <img src="docs/images/overview-light.png" alt="Ebbflow overview with the expected balance at month end, the next payments, spending and budgets">
</picture>

Ebbflow is an open-source, self-hosted alternative to apps like Finanzguru and Finanzfluss Copilot. It
collects your accounts, sorts your spending into categories and shows what your balance will look like
in the coming months. Your data stays in your own database. The interface is in German and English.

> [!IMPORTANT]
> **Ebbflow is at an early stage.** The DKB and Trade Republic connectors are tested against simulated
> banks, but not yet confirmed with real accounts. Check the numbers against your bank and keep backups.

## Features

- **Overview you arrange yourself:** blocks for the month-end balance, what is free per day, the next
  payments, budgets, subscriptions, portfolio and more. Add, remove, resize and move them.
- **Automatic categories:** built-in rules for common German merchants. Correct one transaction and
  Ebbflow applies it to all others from that merchant.
- **Forecast:** finds salary, rent and subscriptions by itself and projects your balance for the next
  three months.
- **Budgets and savings goals:** a monthly limit per category, and goals with the amount needed per month.
- **Notes, tags and splits:** divide one payment over several categories.
- **Portfolio:** positions, gains and value over time, plus interest, dividends and withheld tax per year.
- **File import:** CSV, camt, MT940 and OFX/QFX, for every bank without a connector.
- **On your phone:** installable as an app and reachable from anywhere through Tailscale.

<table>
  <tr>
    <td width="50%"><img src="docs/images/forecast.png" alt="Forecast of the balance for the next three months"></td>
    <td width="50%"><img src="docs/images/budgets.png" alt="Monthly budgets per category"></td>
  </tr>
  <tr>
    <td><img src="docs/images/transactions.png" alt="Transactions with categories, a note and tags"></td>
    <td><img src="docs/images/portfolio.png" alt="Portfolio with value over time and positions"></td>
  </tr>
</table>

<sub>All screenshots show invented data.</sub>

## Quick start

You need [Docker](https://docs.docker.com/get-docker/) with Compose.

```sh
git clone https://github.com/philipphertweck/ebbflow.git
cd ebbflow
docker compose up --build -d
```

Open <http://127.0.0.1:3000> and set a password. Then connect a bank or import a file under
**Verbindungen** (Connections). The language switcher is at the bottom of the menu.

**Just looking?** Start it with a demo bank full of invented transactions:

```sh
EBBFLOW_ENABLE_DEMO_CONNECTOR=true docker compose up --build -d
```

Choose **Demo bank** when you connect a bank. Any login works, any PIN except `0000`, and any 6 digits as
the TAN.

## Supported banks

| Bank | How | Status |
|---|---|---|
| [DKB](docs/connecting-banks.md#dkb) | FinTS, the official German banking interface | Built, not yet confirmed with a real account. Needs a [FinTS product number](docs/connecting-banks.md#dkb) |
| [Trade Republic](docs/connecting-banks.md#trade-republic) | Unofficial API through [pytr](https://github.com/pytr-org/pytr), at your own risk | Built, not yet confirmed with a real account |
| [Any other bank](docs/importing-files.md) | File import: CSV, camt, MT940, OFX/QFX | Built |
| Scalable Capital | | Planned |

Is your bank missing? A connector is a single folder of Python, see
[Adding a connector](CONTRIBUTING.md#adding-a-connector).

## Privacy and security

- **Read-only.** Ebbflow cannot make payments or place orders.
- **PINs are never stored.** You enter yours for each sync. The login name or phone number is saved.
- **Local by default.** All ports are bound to `127.0.0.1`, and there is no cloud account or tracking.
- **Password protected.** One password covers the whole installation; only its hash is stored.
- **Not encrypted at rest.** The database is a normal Postgres volume, so use disk encryption on the machine.

Do not expose Ebbflow directly to the internet. [Phone and remote access](docs/remote-access.md) shows a
safe way.

## Backup, update, forgotten password

```sh
# Back up the database
docker compose exec -T db pg_dump -U ebbflow ebbflow > ebbflow-backup.sql

# Update; the database is migrated on start, so back up first
git pull && docker compose up --build -d

# Remove a forgotten password; the next visit sets a new one, your bank data stays
docker compose exec backend python -m ebbflow.reset_password
```

## Documentation

- [User guide](docs/user-guide.md): how overview, forecast, budgets and categories work
- [Connecting a bank](docs/connecting-banks.md): DKB and Trade Republic
- [Importing files](docs/importing-files.md): CSV, camt, MT940 and OFX/QFX
- [Phone and remote access](docs/remote-access.md): Tailscale and other host names
- [Roadmap](docs/ROADMAP.md): what is built and what is planned
- [Contributing](CONTRIBUTING.md): development setup, tests and new connectors

Built with FastAPI, PostgreSQL and Nuxt.

## License

[AGPL-3.0](LICENSE)
