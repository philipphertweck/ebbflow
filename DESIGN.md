---
name: Ebbflow
description: Household money as a public information system. Flat colour fields for "how much", a departure board for "what comes next".
colors:
  bg: "#ffffff"
  panel: "#f1f4f5"
  line: "#dde4e7"
  ink: "#16222b"
  muted: "#52616b"
  blue: "#1467a3"
  link: "#1467a3"
  on-blue: "#ffffff"
  sky: "#cfe6f6"
  green: "#a9d48f"
  mint: "#dcedcf"
  orange: "#f9b56a"
  peach: "#fde3c5"
  lemon: "#fbf0b8"
  signal: "#ffb000"
  on-signal: "#16222b"
  red: "#b3261e"
  pos: "#2c6e1b"
  warn: "#8a5300"
  scrim: "rgb(15 23 28 / 0.5)"
  cat-1: "#1b74b5"
  cat-2: "#43892a"
  cat-3: "#d06400"
  cat-4: "#2b84ba"
  cat-5: "#9c7700"
  cat-6: "#8557c4"
  cat-7: "#c2416b"
  cat-8: "#0e857b"
  cat-none: "#74838c"
  chart-income: "#1467a3"
  chart-expenses: "#e0700c"
typography:
  hero-number:
    fontFamily: "Archivo Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "52px"
    fontWeight: 700
    lineHeight: 1.1
    letterSpacing: "-0.03em"
  hero-number-phone:
    fontFamily: "Archivo Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "42px"
    fontWeight: 700
    lineHeight: 1.1
    letterSpacing: "-0.03em"
  page-title:
    fontFamily: "Archivo Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "32px"
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: "-0.025em"
  page-title-phone:
    fontFamily: "Archivo Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "26px"
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: "-0.025em"
  tile-number:
    fontFamily: "Archivo Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "27px"
    fontWeight: 700
    lineHeight: 1.4
    letterSpacing: "-0.025em"
  tile-number-narrow:
    fontFamily: "Archivo Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "21px"
    fontWeight: 700
    lineHeight: 1.4
    letterSpacing: "-0.025em"
  block-title:
    fontFamily: "Archivo Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 600
    lineHeight: 1.4
  body:
    fontFamily: "Archivo Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.4
    fontFeature: "tnum"
  button:
    fontFamily: "Archivo Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 600
  small:
    fontFamily: "Archivo Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 400
  tab-label:
    fontFamily: "Archivo Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 400
rounded:
  xs: "2px"
  sm: "2px"
  md: "6px"
  lg: "6px"
  xl: "6px"
spacing:
  gap-phone: "10px"
  gap: "16px"
  pad-phone: "16px"
  pad: "22px"
  pad-hero: "26px"
  page-phone: "16px"
  page-tablet: "24px"
  page-desktop: "44px"
components:
  button-primary:
    backgroundColor: "{colors.blue}"
    textColor: "{colors.on-blue}"
    typography: "{typography.button}"
    rounded: "{rounded.md}"
    padding: "6px 14px"
    height: "42px"
  button-secondary:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.ink}"
    typography: "{typography.button}"
    rounded: "{rounded.md}"
    padding: "6px 14px"
    height: "42px"
  button-secondary-hover:
    backgroundColor: "{colors.line}"
  button-danger:
    backgroundColor: "{colors.red}"
    textColor: "{colors.bg}"
    typography: "{typography.button}"
    rounded: "{rounded.md}"
    padding: "6px 14px"
    height: "42px"
  input:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "6px 12px"
    height: "42px"
  nav-item:
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "0 12px"
    height: "42px"
  nav-item-hover:
    backgroundColor: "{colors.line}"
  nav-item-current:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.bg}"
  tile-hero:
    backgroundColor: "{colors.blue}"
    textColor: "{colors.on-blue}"
    typography: "{typography.hero-number}"
    rounded: "{rounded.md}"
    padding: "{spacing.pad-hero}"
  tile:
    backgroundColor: "{colors.sky}"
    textColor: "{colors.ink}"
    typography: "{typography.tile-number}"
    rounded: "{rounded.md}"
    padding: "{spacing.pad}"
  block:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "{spacing.pad}"
  board-row:
    textColor: "{colors.ink}"
    height: "50px"
  board-row-signal:
    backgroundColor: "{colors.signal}"
    textColor: "{colors.on-signal}"
  tag:
    backgroundColor: "{colors.bg}"
    textColor: "{colors.ink}"
    typography: "{typography.small}"
    rounded: "{rounded.md}"
    padding: "0 8px"
    height: "26px"
---

# Design System: Ebbflow

## Overview

**Creative North Star: "The Departure Board"**

Ebbflow shows household money the way a station shows trains. Large flat colour fields answer "how much". A board of dated rows answers "what comes next". One amber row is the one to notice.

The look is flat and exact. Colour is a surface, not a decoration. Blocks sit on a strict grid and are told apart by their fill, so tiles and panels need no border and no shadow. The current place is near-black, in the sidebar, in the tab bar and in a period switch.

Light and dark mode show the same layout with their own colour values. Desktop and phone show the same functions. Meaning never depends on colour alone: a sign, a word or an icon always says the same thing.

**Key Characteristics:**

- White page, grey-blue panels, flat colour tiles
- One typeface, Archivo, with tabular figures everywhere
- 6px corners
- 12-column grid with equal heights per row
- Near-black marks the current place, amber marks one row
- No shadow or border on tiles and panels

## Colors

Clear signage colours on a cool white and grey-blue ground. All values live in `frontend/app/assets/css/main.css`. The frontmatter holds the light values, the table below the dark ones.

### Primary

- **Signal Blue** (`blue`, #1467a3): the primary button and the hero field. Text on it is white.
- **Link Blue** (`link`, #1467a3): links, text actions, focus outline and caret. It equals `blue` in light mode only. In dark mode it is much lighter, so keep the two tokens apart.

### Secondary

Tile fields. Text on them is always `ink`.

- **Field Green** (`green`, #a9d48f): money you have or receive, such as total balance, income and what is left of the budgets.
- **Field Orange** (`orange`, #f9b56a): money going out, such as expenses and spent budget.
- **Pale Sky** (`sky`, #cfe6f6), **Pale Mint** (`mint`, #dcedcf), **Pale Peach** (`peach`, #fde3c5), **Pale Lemon** (`lemon`, #fbf0b8): all other figures. They separate neighbours in a row and carry no fixed meaning.

### Tertiary

- **Board Amber** (`signal`, #ffb000): the largest income among the rows of the payments board. Text on it is `on-signal` (#16222b). Both stay the same in dark mode.

### Neutral

- **Page** (`bg`, #ffffff): the page, dialogs and the tab bar.
- **Panel** (`panel`, #f1f4f5): sidebar, blocks, fields and secondary buttons.
- **Line** (`line`, #dde4e7): row separators, hover fill, and the empty part of bars and rings.
- **Ink** (`ink`, #16222b): text and, inverted, the current place.
- **Muted** (`muted`, #52616b): secondary text on `bg` and `panel`.
- **Scrim** (`scrim`, rgb(15 23 28 / 0.5)): behind dialogs and sheets, the same in both modes.

### Status

- **Problem Red** (`red`, #b3261e): over budget, errors, overdue and destructive buttons.
- **Incoming Green** (`pos`, #2c6e1b): incoming amounts and gains in lists, always with a plus sign.
- **Caution Brown** (`warn`, #8a5300): incomplete or missing data.

### Categories and charts

- **Category hues** (`cat-1` to `cat-8`, `cat-none`): marks only, never text. `frontend/app/utils/categoryColors.ts` maps each built-in category to a hue. Own categories get one from their id. Eight hues serve more than eight categories, so the name always stands next to the mark.
- **Chart Blue** (`chart-income`, #1467a3): income bars, balance curves, budget bars and the budget ring.
- **Chart Orange** (`chart-expenses`, #e0700c): expense bars in the month chart.

### Dark mode

Tokens not listed keep their light value.

| Token | Dark | Token | Dark |
|---|---|---|---|
| `bg` | #0f171c | `red` | #ff8a7e |
| `panel` | #19242b | `pos` | #8fd077 |
| `line` | #2b3942 | `warn` | #f9b56a |
| `ink` | #e9eff2 | `cat-1` | #3d97d6 |
| `muted` | #a3b3bc | `cat-2` | #5fae40 |
| `blue` | #1b74b5 | `cat-3` | #e8801f |
| `link` | #7dbdf0 | `cat-4` | #7cc4ee |
| `sky` | #143c57 | `cat-5` | #d4a514 |
| `green` | #2f5a22 | `cat-6` | #a985e0 |
| `mint` | #24401b | `cat-7` | #e0719a |
| `orange` | #7a4712 | `cat-8` | #2fb3a6 |
| `peach` | #573613 | `cat-none` | #8798a2 |
| `lemon` | #4d430f | `chart-income` | #2b86c9 |

### Named Rules

**The One Amber Row Rule.** Amber marks one row of a payments board and nothing else. A board without income has no amber row.

**The Red Means Problem Rule.** Red never marks an ordinary expense. Outgoing amounts are `ink` with a minus sign.

**The Token Pair Rule.** Every text and ground pair needs 4.5:1 in both modes. `frontend/tests/unit/contrast.test.ts` checks the pairs. A new pair goes into that test first.

## Typography

**Font:** Archivo Variable, with `ui-sans-serif, system-ui, sans-serif` as fallback. It is bundled with the app, so no font server is contacted.

One family does everything. Weight and size make the hierarchy. Figures are tabular everywhere, so amounts line up in columns.

### Hierarchy

- **Hero number** (700, 52px, 42px on phones, line height 1.1): the one large figure of the dashboard.
- **Page title** (700, 32px, 26px on phones, line height 1.25): one `h1` per page. On the dashboard it is the month.
- **Tile number** (700, 27px): the figure of a tile. It is 21px on phones and from 1024 to 1279px.
- **Subtotal** (700, 21px): the total in a block, the middle of the budget ring, the amount in the transaction dialog.
- **Block title** (600, 16px): the title of a tile, block, list group or day.
- **Body** (400, 15px, line height 1.4): text and rows. Names in a row are 600.
- **Button** (600, 15px): button labels.
- **Small** (400, 13px): table heads, notes, dates, axis labels and navigation groups.
- **Tab label** (400, 12px, 600 when current): the bottom tab bar only.

### Named Rules

**The 13 Pixel Floor Rule.** No text is smaller than 13px. The labels of the bottom tab bar (12px) are the only exception.

**The Sixteen On Phones Rule.** Text in form fields is 16px below 1024px. iOS zooms into smaller fields.

## Layout

The page is a sidebar plus one content column. The sidebar is 236px wide, sticky and visible from 1024px. The content is at most 1360px wide. Its side padding is 16px, 24px from 640px and 44px from 1024px.

Below 1024px a bottom tab bar replaces the sidebar: four pages and "Mehr", which opens a sheet with the rest. The page keeps free space at the bottom for the bar and the safe area.

**Dashboard grid.** 12 columns, 16px gap. Phones have 2 columns and a 10px gap. Tiles in a row have equal height.

| Block width | Phone | 640 to 1023px | From 1024px |
|---|---|---|---|
| `s` | half | half | 3 columns |
| `m` | full | full | 4 columns |
| `l` | full | full | 6 columns |
| `xl` | full | full | 8 columns |
| `full` | full | full | 12 columns |

**Rhythm.** Tiles and blocks have 22px padding, 16px on phones. Small tiles also drop to 16px from 1024 to 1279px. The gap between blocks is the grid gap. The page header has 24px below it, 16px on phones.

**Breakpoints.** 640px, 768px, 1024px and 1280px. Components that appear in blocks of different widths use container queries instead. The payments board, the contract tables and the budget rows drop columns or stack by their own width.

**Lists.** Long lists such as transactions, accounts and categories stand directly on the page with `line` separators. Tables that belong to a block run to the edges of the panel. No page scrolls sideways at 375px.

## Elevation & Depth

Resting surfaces are flat. Depth comes from fill: page, then panel, then a colour field. Dialogs and sheets stand on the scrim and have no shadow. On wider screens they have a 1px `line` ring.

### Shadow Vocabulary

Only layers that float over content without a scrim have a shadow.

- **Menu** (`0 10px 15px -3px rgb(0 0 0 / 0.1), 0 4px 6px -4px rgb(0 0 0 / 0.1)`): dropdown menus, select lists and toasts. It comes from Nuxt UI.
- **Chart tooltip** (`0 1px 3px 0 rgb(0 0 0 / 0.1), 0 1px 2px -1px rgb(0 0 0 / 0.1)`): the value under the pointer in a balance chart.

### Named Rules

**The Flat Field Rule.** Tiles and blocks have no shadow, no border and no gradient. If two neighbours run together, change the fill or the gap.

## Shapes

Corners are 6px on tiles, blocks, buttons, fields, dialogs, tags and category squares. Small marks have 2px corners: legend squares, checkboxes and progress bars. At that size 6px would turn a square into a dot. Category bars have square ends. Phone dialogs fill the screen and have no corners.

Separators are 1px lines in `line`. The points on a balance chart are the only circles besides the budget ring.

Icons are Lucide, 20px in navigation, tiles and buttons. They are 14 to 16px inside a category square. Icons are never drawn with text characters.

Motion is short and only shows a state change. Nuxt UI supplies it: 200ms for dialogs and sheets, 100ms for menus, colour transitions on controls. With `prefers-reduced-motion` it is switched off.

## Components

Nuxt UI is the base. `frontend/app/app.config.ts` sets its look once for the whole app. All controls are at least 42px high, 44px below 1024px. Focus is a 2px `link` outline with 2px offset.

### Buttons

Plain and solid, with one clear main action.

- **Primary:** `blue` with white text. Hover darkens it (brightness 90%).
- **Secondary:** `panel` with `ink` text and no border. Hover and press fill with `line`. On a panel it uses `bg` as fill, or it would disappear.
- **Danger:** `red` with `bg` text, for the last step of a delete. Cancel stands to its left.
- **Ghost:** no fill until hover. Used for row menus and the inactive part of a period switch. On a panel its hover fill is `line`.
- **Icon buttons** are square and have an accessible name.
- **Disabled:** same colours at 75% opacity. **Loading:** a spinner in the button.

### Links

A link on its own is bold `link` text and underlined on hover. A link inside a sentence is always underlined. Short text links get a touch area of at least 44px below 1024px (`touch-link`).

### Tags and filter chips

- **Tag:** 26px high, `bg` fill, 1px `line` border, 13px text. Its touch area is 44px. A click filters by the tag.
- **Active filter:** a secondary button with 13px text and a cross. A click removes the filter.

### Tiles

One figure on one colour field (`Tile.vue`). Title at the top, figure and note at the bottom, icon at the top right. The icon is hidden on phones. The minimum height is 150px, 122px on phones. If a tile has a target, the whole tile is one link. The hero variant is blue, with the 52px figure and no icon.

### Blocks

A `panel` field for lists, tables and charts (`Block.vue`). The title is on the left, one link or action on the right. The flush variant lets rows run to the edges.

A block without data says in one sentence what is missing and links to the place that fixes it. A block that failed says so in red and offers a retry. The other blocks stay usable.

### Inputs / Fields

Filled with `panel`, without a border, 6px corners, 12px side padding. Labels stand above the field, help and errors below. An alert above the submit button names a failed request. Alerts are tinted fields without a border.

### Navigation

- **Sidebar:** 42px rows with a 20px icon and a label, in groups with a small `muted` heading. The current page is `ink` with `bg` text at weight 600. Hover fills with `line`.
- **Tab bar:** icon above label. The current tab has the same inverted fill.
- **Period switch:** the active period is inverted in the same way.

### Dialogs

A `bg` surface on the scrim, at most 512px wide. On phones it fills the screen. Sheets come from the bottom edge, for "Mehr" and for the filters.

### Payments board

The signature component (`PaymentsBoard.vue`). Rows are 50px high with a `line` above each: date, name, account, amount, balance afterwards. Names are 600, amounts 700. Below 576px of its own width it shows date, name and amount only. The amber row also says "Largest income" to screen readers.

### Category mark

An icon in the category hue on a square, followed by the name (`CategoryMark.vue`). The square mixes 14% of the hue into `bg`. It is 28px from 768px and 20px below, and always 20px in lines of small text.

### Bars, ring and balance chart

- **Progress bar:** 8px high, `chart-income` on `line`. Over budget it is full and red, and the text says by how much.
- **Category bar:** 10px high in the category hue. Amount and share stand in the row above.
- **Budget ring:** 176px, one colour, with the spent amount in the middle. Red only when over budget.
- **Balance chart:** a 2px `chart-income` line over a 10% fill of the same colour. Dashed means estimated, and a sentence below the chart says so. Named points are small circles with a label. The chart works with the arrow keys, and a hidden table holds the month ends.

## Do's and Don'ts

### Do:

- **Do** take every colour from a token in `main.css`, with a value for both modes.
- **Do** use `blue` as a fill and `link` for text. They differ in dark mode.
- **Do** put the figure the user came for first, and the note below it.
- **Do** say in words when a figure is estimated, incomplete or missing.
- **Do** use `Tile`, `Block`, `PageHeader`, `RowMenu` and `CategoryMark` before building something new.
- **Do** keep controls at least 42px high, and 44px below 1024px.
- **Do** align amounts to the right and keep them on one line.
- **Do** put rare actions of a row into its menu.

### Don't:

- **Don't** use amber (#ffb000) outside the payments board.
- **Don't** use red for ordinary expenses.
- **Don't** put a shadow, border or gradient on a tile or block.
- **Don't** put a block inside another block.
- **Don't** use a category hue for text, or a category mark without its name.
- **Don't** put `muted`, `link` or status text on a colour tile. Use `ink`.
- **Don't** set text below 13px outside the tab bar.
- **Don't** put a small label above a heading.
- **Don't** load fonts, icons or scripts from another server.
