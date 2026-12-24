import { expect, test, type Page } from '@playwright/test'
import { accountsOf, answerTan, connectDemo, connectionId, dialog, startSync } from './demo'

// Notes, tags and splits hang on this run's transactions: deleting the connection removes them all.
const run = Date.now()
const login = `txn-${run}`.replace(/0/g, 'x')
const label = `Demo ${login}`
const note = `Present for Kim ${run}`
const tag = `trip-${run}`
const merchant = 'Demo Drogerie'

test.describe.configure({ mode: 'serial', timeout: 90_000 })

type Tx = {
  id: number, counterparty_name: string, account_name: string, booking_date: string, amount: string, category_id: number | null, category_source: string | null
  note: string | null, tags: string[], splits: { category_id: number | null, amount: string }[]
}
type Total = { category_id: number | null, side: string, total: string, count: number }

const get = async (page: Page, url: string) => (await page.request.get(url)).json()
const cents = (amount: string) => Math.round(Number(amount) * 100)
const euro = (amount: string) =>
  new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'EUR' }).format(Number(amount)).replace('-', '−')

let giro: number
let tx: Tx // an expense of the previous month

const current = async (page: Page): Promise<Tx> =>
  (await get(page, `/api/transactions?account_id=${giro}&limit=200`)).items.find((t: Tx) => t.id === tx.id)
const row = (page: Page) => page.getByTestId('tx-row').filter({ has: page.getByTestId(`category-${tx.id}`) })

async function openList(page: Page, query = '') {
  await page.goto(`/transactions?account=${giro}&from=${tx.booking_date}&to=${tx.booking_date}${query}`)
  await page.waitForLoadState('networkidle')
}

// The dialog is named after the counterparty and repeats amount and account.
async function expectDialog(page: Page) {
  await expect(dialog(page)).toHaveAccessibleName(tx.counterparty_name)
  await expect(dialog(page)).toContainText(euro(tx.amount.replace('-', ''))) // whichever minus sign it has
  await expect(dialog(page)).toContainText(tx.account_name)
}

async function openDialog(page: Page) {
  await page.getByTestId(`category-${tx.id}`).click()
  await expectDialog(page)
}

async function save(page: Page) {
  await dialog(page).getByRole('button', { name: 'Save' }).click()
  await expect(dialog(page)).toHaveCount(0)
}

async function choose(page: Page, name: string, option: string) {
  await page.getByRole('combobox', { name, exact: true }).click()
  await page.getByRole('option', { name: option, exact: true }).click()
}

const moreFilters = (page: Page) => page.getByRole('button', { name: /^Filter( \(\d+\))?$/ })

const expectNoHorizontalScroll = async (page: Page) =>
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)

test.afterAll(async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL })
  const id = await connectionId(page, label)
  if (id) await page.request.delete(`/api/connections/${id}`, { data: {} })
  await page.close()
})

test('a note alone leaves the automatic category and the rules alone', async ({ page }) => {
  await connectDemo(page, login, label)
  await startSync(page, label, '1234')
  await answerTan(page)
  await expect(dialog(page).getByText(/5 accounts/)).toBeVisible()
  giro = (await accountsOf(page, label)).find(a => a.bank_name === 'Girokonto')!.id
  const month = (await get(page, '/api/overview/months?months=12')).months.at(-2).month
  const { items } = await get(page, `/api/transactions?account_id=${giro}&limit=200`)
  tx = items.find((t: Tx) =>
    t.counterparty_name === merchant && t.booking_date.startsWith(month) && cents(t.amount) < -200)
  expect(tx.category_id).not.toBeNull()
  const rules = await get(page, '/api/category-rules')

  const writes: string[] = []
  page.on('request', (r) => {
    if (r.method() === 'PUT' || r.method() === 'PATCH') writes.push(`${r.method()} ${new URL(r.url()).pathname}`)
  })
  await openList(page)
  await openDialog(page)
  await expect(dialog(page).getByRole('checkbox')).toHaveCount(0)
  await dialog(page).getByRole('textbox', { name: 'Note' }).fill(note)
  await save(page)

  expect(writes).toEqual([`PATCH /api/transactions/${tx.id}`])
  await expect(row(page).getByTestId('note')).toHaveText(note)
  const after = await current(page)
  expect([after.category_id, after.category_source]).toEqual([tx.category_id, tx.category_source])
  expect(await get(page, '/api/category-rules')).toEqual(rules)
})

test('search finds the note; a tag filters the list and survives a reload', async ({ page }) => {
  await openList(page)
  await openDialog(page)
  // Not confirmed with Enter: leaving the field must keep the tag.
  await dialog(page).getByRole('textbox', { name: 'Tags' }).fill(tag)
  await save(page)
  await expect(row(page).getByRole('button', { name: `Filter by tag ${tag}` })).toBeVisible()

  await page.goto('/transactions')
  await page.waitForLoadState('networkidle')
  await page.getByRole('searchbox').fill(note)
  await expect(page.getByTestId('tx-row')).toHaveCount(1)
  await expect(row(page)).toBeVisible()
  await page.getByRole('button', { name: 'Reset all' }).click()

  await openList(page)
  // A small chip with a touch area of 44px: a tap 8px above or below it still hits it.
  const chip = row(page).getByRole('button', { name: `Filter by tag ${tag}` })
  await chip.scrollIntoViewIfNeeded()
  const chipBox = (await chip.boundingBox())!
  expect(chipBox.height).toBeLessThanOrEqual(28)
  for (const y of [chipBox.y - 8, chipBox.y + chipBox.height + 8]) {
    const hit = await page.evaluate(([x, y]) => document.elementFromPoint(x!, y!)?.getAttribute('aria-label'),
      [chipBox.x + chipBox.width / 2, y])
    expect(hit).toBe(`Filter by tag ${tag}`)
  }
  // The dialog's tags look like the chips of the list.
  const look = (el: Element) => {
    const s = getComputedStyle(el)
    return [s.borderRadius, s.fontWeight, s.fontSize, s.backgroundColor, s.color]
  }
  const listLook = await chip.evaluate(look)
  await openDialog(page)
  const inputChip = dialog(page).locator('[data-slot="item"]')
  expect(await inputChip.evaluate(look)).toEqual(listLook)
  await expect(inputChip.getByRole('button')).toBeVisible()
  // Focus shows as one ring around the field, none around the text input inside it.
  const tags = dialog(page).getByRole('textbox', { name: 'Tags' })
  await tags.focus()
  await expect(tags).toHaveCSS('outline-style', 'none')
  await expect(tags.locator('..')).toHaveCSS('outline-style', 'solid')
  await expect(tags.locator('..')).toHaveCSS('outline-width', '2px')
  await page.keyboard.press('Escape')
  await expect(dialog(page)).toBeHidden()
  await chip.click()
  await expect(page).toHaveURL(new RegExp(`tag=${tag}`))
  await page.goto(`/transactions?tag=${tag}`)
  await page.waitForLoadState('networkidle')
  await expect(page.getByTestId('tx-row')).toHaveCount(1)
  await page.reload()
  await page.waitForLoadState('networkidle')
  await expect(page.getByRole('button', { name: `Remove filter: Tags: ${tag}` })).toBeVisible()
  await expect(moreFilters(page)).toHaveText('Filter (1)')
  await moreFilters(page).click()
  await expect(page.getByRole('combobox', { name: 'Filter by tag' })).toContainText(tag)
  await expect(page.getByTestId('tx-row')).toHaveCount(1)
  await choose(page, 'Filter by tag', 'All tags')
  await expect(page).toHaveURL('/transactions')
})

test('a split moves the amounts in the overview; a rest blocks saving; removing it restores', async ({ page }) => {
  const categories: { id: number, key: string | null }[] = await get(page, '/api/categories')
  const id = (key: string) => categories.find(c => c.key === key)!.id
  const month = tx.booking_date.slice(0, 7)
  const totals = async (): Promise<Total[]> => (await get(page, `/api/overview/categories?month=${month}`)).items
  const sum = (items: Total[], category: number) =>
    cents(items.find(i => i.side === 'expense' && i.category_id === category)?.total ?? '0')
  const before = await totals()
  const whole = -cents(tx.amount)
  const rest = ((whole - 150) / 100).toFixed(2)

  await openList(page)
  await openDialog(page)
  await dialog(page).getByRole('button', { name: 'Split', exact: true }).click()
  await expect(dialog(page).getByRole('combobox', { name: 'Category', exact: true })).toHaveCount(0)
  await choose(page, 'Category of part 1', 'Gifts & donations')
  await choose(page, 'Category of part 2', 'Education')
  await dialog(page).getByLabel('Amount of part 1').fill('1,50')
  const submit = dialog(page).getByRole('button', { name: 'Save' })
  await expect(submit).toBeDisabled()
  await dialog(page).getByLabel('Amount of part 2').fill('0.01')
  await expect(dialog(page).getByTestId('split-remainder')).toContainText(euro(((whole - 151) / 100).toFixed(2)))
  await expect(submit).toBeDisabled()
  // A third row can be added and removed again.
  await dialog(page).getByRole('button', { name: 'Add part' }).click()
  await dialog(page).getByRole('button', { name: 'Remove part 3' }).click()
  await dialog(page).getByLabel('Amount of part 2').fill(rest)
  await expect(dialog(page).getByTestId('split-remainder')).toContainText(euro('0'))
  await save(page)

  await expect(page.getByTestId(`category-${tx.id}`)).toHaveText('Split')
  await expect(page.getByTestId(`category-${tx.id}`)).toHaveAccessibleName(/Split \(Gifts & donations, Education\)/)
  const after = await totals()
  expect(sum(after, id('gifts')) - sum(before, id('gifts'))).toBe(150)
  expect(sum(after, id('education')) - sum(before, id('education'))).toBe(whole - 150)
  expect(sum(before, tx.category_id!) - sum(after, tx.category_id!)).toBe(whole)
  await page.goto(`/?month=${month}`)
  await expect(page.getByTestId(`total-expense-${id('gifts')}`))
    .toContainText(euro((sum(after, id('gifts')) / 100).toFixed(2)))

  await openList(page)
  await openDialog(page)
  await expect(dialog(page).getByLabel('Amount of part 1')).toHaveValue('1.50')
  await dialog(page).getByRole('button', { name: 'Remove split' }).click()
  await save(page)
  expect((await current(page)).splits).toEqual([])
  expect(await totals()).toEqual(before)
})

test('a failed request is named, and saving again sends only what is missing', async ({ page }) => {
  await openList(page)
  await openDialog(page)
  await dialog(page).getByRole('textbox', { name: 'Note' }).fill(`${note} again`)
  await choose(page, 'Category', 'Education')
  await dialog(page).getByRole('checkbox').uncheck()
  await page.route('**/category', r => r.fulfill({ status: 500, json: { detail: 'Boom' } }))
  await dialog(page).getByRole('button', { name: 'Save' }).click()
  await expect(dialog(page)).toContainText('Not saved: Category. Boom Everything else was saved.')
  expect((await current(page)).note).toBe(`${note} again`)

  await page.unroute('**/category')
  const writes: string[] = []
  page.on('request', (r) => {
    if (r.method() === 'PUT' || r.method() === 'PATCH') writes.push(r.method())
  })
  await save(page)
  expect(writes).toEqual(['PUT'])
  await expect(row(page).getByTestId('note')).toHaveText(`${note} again`)
  await expect(page.getByTestId(`category-${tx.id}`)).toContainText('Education')
})

test('fits 375 px: table and split dialog without horizontal page scrolling', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 })
  await openList(page)
  await expectNoHorizontalScroll(page)
  await openDialog(page)
  await dialog(page).getByRole('button', { name: 'Split', exact: true }).click()
  // The longest category name must not push the row out of the dialog.
  await choose(page, 'Category of part 1', 'Household & drugstore')
  await expectNoHorizontalScroll(page)
  const box = (await dialog(page).getByRole('button', { name: 'Remove part 2' }).boundingBox())!
  expect(box.x + box.width).toBeLessThanOrEqual(375)
})

test('rows are grouped by day; the whole row opens the dialog, by keyboard too', async ({ page }) => {
  await openList(page)
  await expect(page.getByRole('heading', { level: 2 })).toContainText(/\d+ \w+|Today|Yesterday/)
  const box = (await row(page).boundingBox())!
  await page.mouse.click(box.x + 20, box.y + box.height / 2)
  await expectDialog(page)
  await page.keyboard.press('Escape')
  await expect(dialog(page)).toHaveCount(0)
  await page.getByTestId(`category-${tx.id}`).focus()
  await page.keyboard.press('Enter')
  await expectDialog(page)
})

test('filter chips remove one filter at a time', async ({ page }) => {
  await openList(page)
  const chips = page.getByRole('list', { name: 'Active filters' })
  await expect(chips.getByRole('button')).toHaveCount(4) // account, from, to and "Reset all"
  await chips.getByRole('button', { name: /^Remove filter: From/ }).click()
  await expect(page).not.toHaveURL(/from=/)
  await expect(page).toHaveURL(new RegExp(`account=${giro}`))
})

test('phone: search and "Filter" only, the rest in a sheet; category and amount visible', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 })
  await page.goto('/transactions')
  await page.waitForLoadState('networkidle')
  await expect(page.getByRole('combobox')).toHaveCount(0)
  const first = page.getByTestId('tx-row').first()
  await expect(first.getByRole('button', { name: /^Category for / })).toBeInViewport()
  await expect(first.getByText(/[+−]€/)).toBeInViewport()
  await moreFilters(page).click()
  const accounts: { id: number, name: string }[] = await get(page, '/api/accounts')
  await page.getByRole('combobox', { name: 'Filter by account' }).click()
  // Other demo connections in the database may name an account alike.
  await page.getByRole('option', { name: accounts.find(a => a.id === giro)!.name, exact: true }).first().click()
  await expect(page).toHaveURL(/account=\d+/)
  await dialog(page).getByLabel('From', { exact: true }).fill(tx.booking_date)
  await page.keyboard.press('Escape')
  await expect(moreFilters(page)).toHaveText('Filter (2)')
  await expectNoHorizontalScroll(page)
})
