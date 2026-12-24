# User guide

[Connecting a bank](connecting-banks.md) · [Importing files](importing-files.md) · [Phone and remote access](remote-access.md)

## Password

On the first visit Ebbflow asks you to set a password (at least 10 characters). It protects the whole
installation: without a login nothing but the health check is readable. Whoever opens the page
first sets it, so do this before you make Ebbflow reachable from anywhere else.

A login lasts until 30 days without use. You can change the password under **Profil** (Profile), at
the bottom of the menu or behind **Mehr** (More) on the phone, which logs out all other devices. After 5 wrong passwords in a row, logins are
refused for a while.

**Forgotten the password?** Remove it on the machine that runs Ebbflow; the next visit sets a new
one. All sessions end, your bank data stays.

```sh
docker compose exec backend python -m ebbflow.reset_password
```

## Language

The interface is available in German (default) and English. On the first visit the browser's
language decides; the switcher next to **Profil** overrides it and is remembered in a cookie.
The detected language is stored in that cookie too; the switcher changes it.

## Overview

The start page (**Übersicht**) is made of blocks. By default it shows the balance expected at month
end, what is free per day, your total balance, the next payments, spending per category,
subscriptions and insurances, portfolio, savings goals, budgets and two balance curves. The arrows
next to the month change the month for the blocks that belong to one.

**Anpassen** (Customize) lets you add and remove blocks, set their width and move them by dragging or
with the arrow buttons. Nothing is kept until you press **Fertig** (Done). The layout is stored in
your installation, so every device shows the same one.

- **Free per day.** Today's balance of your current accounts and credit cards, plus and minus the
  regular payments expected before your next salary, divided by the days until then (without a known
  salary: until the end of the month). Spending that much every day would bring the balance down to
  zero: it keeps no reserve and sets nothing aside for savings goals.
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

## Categories, notes and tags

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
[backend/ebbflow/default_rules.py](../backend/ebbflow/default_rules.py) are welcome.
