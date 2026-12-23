# Milestone 13: Redesign and customizable dashboard

Status: approved direction, 2026-12-23. The user picked the look on a decision page ("München 72" mixed
with "Abfahrtstafel") and asked for a dashboard made of building blocks they arrange themselves.
Desktop and phone matter equally.

## Why

Audit of 2026-12-23 (11/20): the primary green has a contrast of 2.2:1 in light mode, on nearly every page;
on a phone the transactions table hides category and amount; ten equal navigation entries; no page titles, no
`main` landmark; controls 28 to 32 px high; long single-column lists; the look is the Nuxt UI default.

## Goals

- Every page uses one visual system, in light and dark, at 375 px and on desktop, WCAG 2.2 AA.
- The overview is a dashboard: the user adds, removes, reorders and resizes blocks. It is stored on the server, so
  phone and desktop show the same blocks.
- All existing functions, texts about estimated or missing figures, and data rules stay.

Non-goals: new analyses, transfers, several dashboards, free pixel placement, changes to sync or import logic.

## Visual system

Flat and exact: coloured fields on a strict 12-column grid, near-black for the current place, amber for the one row to
notice. No gradients, no shadows on cards, no borders around cards, no nested cards, no small label above headings.

- **Type:** Archivo variable (`@fontsource-variable/archivo`, bundled, no request to a font server). Tabular figures
  everywhere. Page title 32/26 px (desktop/phone) 700, block title 16 px 600, hero number 52/42 px 700, tile number
  27/21 px 700, body 15 px, small 13 px and never smaller, except the phone tab bar (12 px).
- **Shape:** radius 6 px everywhere. Controls 42 px high (phone at least 44). Gap 16 px, on the phone 10.
- **Tokens** (light / dark), defined once in `main.css` and mapped onto the Nuxt UI variables:

| Token | Light | Dark | Use |
|---|---|---|---|
| bg | #ffffff | #0f171c | page |
| panel | #f1f4f5 | #19242b | sidebar, neutral blocks, inputs, secondary buttons |
| line | #dde4e7 | #2b3942 | row separators |
| ink | #16222b | #e9eff2 | text, current navigation entry (inverted) |
| muted | #52616b | #a3b3bc | secondary text |
| blue | #1467a3 | #1b74b5 | primary button, hero field; text on it is white |
| link | #1467a3 | #7dbdf0 | links and text actions |
| sky, green, mint, orange, peach, lemon | #cfe6f6 #a9d48f #dcedcf #f9b56a #fde3c5 #fbf0b8 | #143c57 #2f5a22 #24401b #7a4712 #573613 #4d430f | tiles; text on them is ink |
| signal | #ffb000 (text #16222b) | same | the largest income among the rows of the payments board (the salary, not a few euros of interest); nothing else |
| red | #b3261e | #ff8a7e | over budget, errors, destructive |
| pos | #2c6e1b | #8fd077 | incoming money, gains |

- **Categories have a colour** (square 10 px plus the name, bars): a fixed map from built-in key to one of eight chart
  hues, own categories by id. The name always stands next to it.
- **Amounts:** outgoing in ink, incoming in `pos` with a plus sign. Red only means "problem".
- Icons: Lucide (already used), 20 px, one stroke width. No arrows as text characters.
- Motion: 150 to 200 ms for state changes only; none with `prefers-reduced-motion`.

## Shell

- **From 1024 px:** sidebar, 236 px, sticky. Logo and name, then Übersicht; *Geld*: Buchungen, Konten, Depot; *Planen*:
  Budgets & Ziele, Verträge, Prognose; *Einrichten*: Kategorien, Verbindungen. At the bottom: language, and a profile menu
  with appearance (System, Hell, Dunkel), Status, change password, log out.
- **Below:** a bottom bar with Übersicht, Buchungen, Budgets, Verträge, Mehr. "Mehr" opens a sheet with the other pages and
  the settings of the sidebar's bottom. Respect `env(safe-area-inset-bottom)`.
- `main` landmark, skip link, `aria-current`, a title per page ("Buchungen · Ebbflow").
- Page header component: title, optional month switch next to it, actions on the right.
- The login page has no navigation: logo, form and the language switch.

## Dashboard

Header: month title with previous/next, "Anpassen" (Customize), "Synchronisieren" (goes to the connections page).
The month applies to the blocks marked M.

| Block | Shows | Widths |
|---|---|---|
| `month_end` | forecast balance at month end, today's balance, expected change | M, L |
| `net_worth` | total balance, number of accounts | S, M |
| `spent` (M) | expenses, "of … income" | S, M |
| `upcoming` | the board: date, name, account, amount, balance after that day; largest income in signal | M, L, XL |
| `categories` (M) | spending per category, links to the transactions | M, L |
| `balance_history` | the existing balance curve, 3/12 months, the "estimated" note | L, XL |
| `months` (M) | income and expenses per month, selects the month | L, XL |
| `budgets` (M) | total and the closest three | M, L |
| `goals` | savings goals with progress | S, M |
| `subscriptions` | number and monthly sum of contracts in "Freizeit & Unterhaltung" | S, M |
| `insurances` | the same for "Versicherungen" | S, M |
| `contracts` | the same for all regular expenses | S, M |
| `depot` | value, gain | S, M |
| `capital_income` | received this year, withheld tax | S, M |
| `recent` | the last five transactions | M, L |
| `uncategorized` | number of transactions without a category, links to them | S, M |

Widths in columns of 12: S 3, M 4, L 6, XL 8, and `full` 12 for the ones that allow XL. Between 640 and 1023 px: S 6, others 12.
Phone: S takes half, all others the full width. Rows of tiles have equal height.

Default order: month_end L, net_worth S, spent S, upcoming XL, categories M, subscriptions S, insurances S, depot S, goals S,
budgets L, balance_history L.

**A block without data** says in one sentence what is missing and links to where it comes from (for example "Noch keine
Budgets. Budget anlegen"). A block whose request fails says so in its own field; the others stay. `month_end` keeps the rule of
today's overview: hidden figure without a covered balance. The figure "expected change" is month end minus today and contains
estimated everyday spending, so it is called "voraussichtlich", never "due".

**Customize mode:** "Anpassen" turns the grid into edit mode: every block gets a bar with move earlier, move later, width, remove;
blocks can also be dragged by their handle with a mouse. "Baustein hinzufügen" opens a list of the blocks not in use, each with
a one-line description. "Fertig" saves, "Abbrechen" restores, "Standard wiederherstellen" loads the default order (saved with
"Fertig"). Everything works with the keyboard; moving announces the new position in a live region and keeps the focus on the
button. Leaving with unsaved changes asks nothing and discards them.

**API:** `GET /api/dashboard` → `{"blocks": [{"type": "...", "width": "s"}], "is_default": true}`; `PUT` the same without
`is_default`. Unknown types, widths a block does not allow, and duplicates are refused with 422. An empty list is allowed.
Stored as one row (`dashboard`, JSONB) in migration 0010. Unknown types found in the database (after a downgrade) are left out
when reading. Requests are made only for the blocks shown.

## Additions after a second reference (2026-12-23)

The user liked a budget dashboard template (Money Planner). Decision: the look stays, four ideas come in. Nothing is copied from it.

1. **Block `per_day`** (S, M), "Frei pro Tag": what can be spent per day until the next salary. Accounts: those the forecast covers.
   `free = today's balance + all expected fixed payments, in and out, before payday`; `per day = free / days from today to the day before payday`,
   rounded down to the cent. Payday is the next date of the largest expected income; without one, the end of the month counts and the
   text says so. Estimated everyday spending is not deducted: it is what the figure is for. Note: "bis zum Gehalt am 01.01., danach
   wäre das Konto bei 0 €". If `free` is zero or less: 0,00 € and "es fehlen X €". Hidden figure without a covered balance, as for `month_end`.
2. **Block `balance_ahead`** (L, XL, full), "Kontostand bis zum Gehalt": the covered accounts over the last 30 days (solid) and from today to
   some days after payday (dashed), "Heute" and the lowest expected point before payday marked with date and amount. The estimated part is
   called that in words. The forecast page marks the lowest point and dashes the future in the same way.
   It does not go into `balance_history`: that curve shows all accounts, the forecast only the covered ones.
3. **Budget ring** in the block `budgets`: spent share as a ring in one colour (red only when over budget), in the middle the amount spent,
   "von X €" and the days left of the month (current month only), beside or below it the closest budgets as rows.
4. **Category icons:** `CategoryMark` shows a Lucide icon in the category's colour on a quiet square instead of the plain square; own
   categories get a neutral tag icon in their colour. Bars and rings keep the plain colour.

Default order now: month_end L, per_day S, net_worth S, upcoming XL, categories M (with the total), subscriptions S, insurances S, depot S,
goals S, budgets M, balance_ahead XL, balance_history full. `spent` stays available.

## Pages

- **Buchungen:** a list grouped by day ("Heute", "Gestern", "Dienstag, 22. Dezember", with the year if it is not the current one),
  name and purpose/note, tags, account, category with colour, amount. The whole row opens the existing dialog. Search field plus
  account and category; the rest behind "Filter" with the number of active ones; active filters appear as removable chips. On
  the phone only search and "Filter". No sideways scrolling.
- **Budgets & Ziele:** budgets and goals as rows with bars; change/remove in a menu per row.
- **Verträge:** the monthly sums as tiles; one table-like list per direction with next date, interval, amount; "Kein Vertrag" in a
  menu per row.
- **Prognose:** month ends as tiles, curve, the board (same component as on the dashboard).
- **Depot, Kapitalerträge:** value and gain as tiles, curve, positions; same rows on the phone as today.
- **Konten:** grouped by kind with a sum per group and currency; edit in the row.
- **Kategorien:** two columns on desktop (categories left, rules right); rename/delete in a menu per row; built-in categories in a
  two-column list with their colours.
- **Verbindungen:** one block per connection with last sync, primary action, delete in a menu.
- **Dialogs, login, status:** new tokens and spacing only, behaviour unchanged. On the phone dialogs fill the screen.

## Testing

- Backend: default, save, read back, every 422 case, unknown stored type, login needed, migration up and down.
- Frontend unit: block catalogue, layout operations (add, remove, move, resize), category colours, day grouping, contrast of
  every token pair (computed from `main.css`, both modes, at least 4.5:1).
- Browser: customize on desktop and see it on the phone, keyboard only, cancel, default, failing block, empty installation; no
  sideways scrolling at 375 px on any page; category and amount visible on the phone. Existing tests are adapted where the
  structure changed, never weakened in what they check.
