# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

People in Germany who run their own small server and want to see their household money without handing it
to a cloud service. The maintainer is the first user. They open Ebbflow at a desk to sort and check
transactions, and on the phone to look up a balance or a budget. Both devices matter
equally (confirmed by the user 2026-12-23); the rest is inferred from the repository.

## Product Purpose

Bring all bank and broker accounts into one place, sort spending into categories and show what the balance
will look like in the coming months. It works when a glance answers "how much do I have, where did it go,
what is still to come".

## Positioning

Self-hosted and read-only: the data stays in the user's own database and Ebbflow cannot move money.

## Operating Context

Sync is started by hand and approved in the bank's app. Files are imported for banks without a connector.
Typical visits: check the month, correct categories, look at the forecast before a larger expense.

## Capabilities and Constraints

- Overview, budgets and savings goals, forecast, contracts, portfolio, capital income, transactions
  (search, filters, categories, notes, tags, splits), categories and rules, accounts, connections, login.
- German (default) and English. Light and dark mode. Desktop and phone (PWA).
- Nuxt 4, Nuxt UI and Tailwind. No transfers, no payments.
- The overview is a dashboard of building blocks (forecast, net worth, subscriptions, insurances, budgets and
  more) that the user chooses and arranges. Confirmed by the user 2026-12-23.
- One currency per view; missing or estimated figures are always named as such.

## Brand Commitments

- Name: Ebbflow. App icon: two waves, white and light teal, on deep teal (`frontend/public/icons/icon.svg`).
- User's reference for the level of clarity: the "Finance" app (grouped side navigation, generous space,
  clear hierarchy). It must not be copied one to one.

## Evidence on Hand

The demo bank supplies invented accounts, transactions and positions. No testimonials or usage figures exist.

## Product Principles

- The number the user came for is the first thing they see.
- Never hide that a figure is estimated, incomplete or old.
- Correcting something is quicker than explaining it.
- Same control, same place, same word on every page.

## Accessibility & Inclusion

WCAG 2.2 AA in both colour modes, full keyboard use, no meaning by colour alone.
