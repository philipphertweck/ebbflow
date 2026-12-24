import { expect, test, type Page } from '@playwright/test'
import { accountsOf, answerTan, connectDemo, connectionId, dialog, startSync } from './demo'

// Rules are global to the database: everything created here is removed again in afterAll.
const run = Date.now()
const login = `cat-${run}`.replace(/0/g, 'x')
const label = `Demo ${login}`
const giro = `Giro ${login}`
const own = `Snacks ${run}`
// Demo merchants the specs change; their rules are removed afterwards.
const patterns = ['demo kino', 'demo drogerie', 'demo tankstelle']

test.describe.configure({ mode: 'serial', timeout: 90_000 })

type Category = { id: number, key: string | null, name: string | null }
type Tx = { id: number, counterparty_name: string | null, category_id: number | null, category_source: string | null }

async function categories(page: Page): Promise<Category[]> {
  return (await page.request.get('/api/categories')).json()
}
const builtIn = async (page: Page, key: string) => (await categories(page)).find(c => c.key === key)!.id

async function giroId(page: Page): Promise<number> {
  return (await accountsOf(page, label)).find(a => a.bank_name === 'Girokonto')!.id
}

// Category ids of this run's Girokonto transactions with one counterparty (newest 200).
async function categoriesOf(page: Page, counterparty: string): Promise<(number | null)[]> {
  const r = await page.request.get(`/api/transactions?account_id=${await giroId(page)}&limit=200`)
  const items: Tx[] = (await r.json()).items
  const mine = items.filter(t => t.counterparty_name === counterparty)
  expect(mine.length).toBeGreaterThan(1)
  return [...new Set(mine.map(t => t.category_id))]
}

async function choose(page: Page, combobox: ReturnType<Page['getByRole']>, option: string) {
  await combobox.click()
  await page.getByRole('option', { name: option, exact: true }).click()
}

async function openTransactions(page: Page) {
  await page.goto('/transactions')
  await page.waitForLoadState('networkidle')
  await choose(page, page.getByRole('combobox', { name: 'Filter by account' }), giro)
}

// Rename, delete and reset sit in the "..." menu of a category's row.
async function menu(page: Page, row: ReturnType<Page['getByTestId']>, item: string) {
  await row.getByRole('button', { name: /^Actions: / }).click()
  await page.getByRole('menuitem', { name: item }).click()
}

const categoryButton = (page: Page, counterparty: string) =>
  page.getByRole('button', { name: `Category for ${counterparty}:` }).first()

async function setCategory(page: Page, counterparty: string, option: string) {
  await categoryButton(page, counterparty).click()
  await choose(page, dialog(page).getByRole('combobox'), option)
}

async function save(page: Page) {
  await dialog(page).getByRole('button', { name: 'Save' }).click()
  await expect(dialog(page)).toHaveCount(0)
}

test.afterAll(async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL })
  const remove = (url: string) => page.request.delete(url, { data: {} })
  const rules: { id: number, pattern: string }[] = await (await page.request.get('/api/category-rules')).json()
  for (const r of rules.filter(r => patterns.includes(r.pattern))) await remove(`/api/category-rules/${r.id}`)
  for (const c of (await categories(page)).filter(c => c.name === own)) await remove(`/api/categories/${c.id}`)
  const id = await connectionId(page, label)
  if (id) await remove(`/api/connections/${id}`)
  await page.close()
})

test('a sync gives every transaction a category by itself', async ({ page }) => {
  await connectDemo(page, login, label)
  await startSync(page, label, '1234')
  await answerTan(page)
  await expect(dialog(page).getByText(/5 accounts/)).toBeVisible()
  // Every demo connection names its accounts alike: rename to pick this run's in the filter.
  await page.request.patch(`/api/accounts/${await giroId(page)}`, { data: { display_name: giro } })

  expect(await categoriesOf(page, 'Demo Kino')).toEqual([await builtIn(page, 'entertainment')])
  await openTransactions(page)
  await expect(categoryButton(page, 'Demo Kino')).toContainText('Leisure & entertainment')
  await choose(page, page.getByRole('combobox', { name: 'Filter by category' }), 'Uncategorized')
  // The demo's streaming subscription is the one merchant no default rule knows.
  const rows = page.getByTestId('tx-row')
  await expect(rows.first()).toContainText('Demo Streaming')
  await expect(rows.filter({ hasNotText: 'Demo Streaming' })).toHaveCount(0)
})

test('"Always for" updates the other transactions of that counterparty', async ({ page }) => {
  await openTransactions(page)
  await setCategory(page, 'Demo Kino', 'Gifts & donations')
  await expect(dialog(page).getByRole('checkbox', { name: 'Always for Demo Kino' })).toBeChecked()
  await save(page)
  await expect(page.getByText(/\d+ other transactions? updated/).first()).toBeVisible()
  await expect(categoryButton(page, 'Demo Kino')).toContainText('Gifts & donations')
  expect(await categoriesOf(page, 'Demo Kino')).toEqual([await builtIn(page, 'gifts')])
})

test('"Automatic" and deleting the rule restore the default', async ({ page }) => {
  await openTransactions(page)
  await setCategory(page, 'Demo Kino', 'Automatic')
  await expect(dialog(page).getByRole('checkbox')).toHaveCount(0)
  await save(page)

  await page.goto('/categories')
  await page.waitForLoadState('networkidle')
  await page.getByRole('button', { name: 'Delete rule: Counterparty is “demo kino”' }).click()
  await expect(page.getByText('Counterparty is “demo kino”')).toHaveCount(0)
  expect(await categoriesOf(page, 'Demo Kino')).toEqual([await builtIn(page, 'entertainment')])
})

test('own category: create, use it in a rule and on a transaction, rename, delete', async ({ page }) => {
  await page.goto('/categories')
  await page.waitForLoadState('networkidle')
  await page.getByLabel('Name', { exact: true }).fill(own)
  await page.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(page.getByRole('button', { name: `Actions: ${own}` })).toBeVisible()

  await page.getByLabel('Text contains').fill('Einkauf Demo Tankstelle')
  await choose(page, page.getByRole('combobox', { name: 'Category' }), own)
  await page.getByRole('button', { name: 'Add rule' }).click()
  const rule = page.getByTestId('rule').filter({ hasText: 'Text contains “einkauf demo tankstelle”' })
  await expect(rule).toContainText(own)
  const id = (await categories(page)).find(c => c.name === own)!.id
  expect(await categoriesOf(page, 'Demo Tankstelle')).toEqual([id])

  await openTransactions(page)
  await setCategory(page, 'Demo Drogerie', own)
  await dialog(page).getByRole('checkbox').uncheck()
  await save(page)
  await expect(categoryButton(page, 'Demo Drogerie')).toContainText(own)
  // Filtering by the category, then moving a row out of it, removes that row.
  await choose(page, page.getByRole('combobox', { name: 'Filter by category' }), own)
  const rows = page.getByTestId('tx-row')
  await expect(rows.first()).toBeVisible()
  await expect(rows.filter({ hasNotText: own })).toHaveCount(0)
  await setCategory(page, 'Demo Drogerie', 'Automatic')
  await save(page)
  await expect(categoryButton(page, 'Demo Drogerie')).toHaveCount(0)

  await page.goto('/categories')
  await page.waitForLoadState('networkidle')
  const row = page.getByTestId(`category-row-${id}`)
  await menu(page, row, 'Rename')
  await row.getByRole('textbox').fill(`${own} 2`)
  await row.getByRole('button', { name: 'Save' }).click()
  await expect(row).toContainText(`${own} 2`)
  await menu(page, row, 'Rename')
  await row.getByRole('textbox').fill(own)
  await row.getByRole('button', { name: 'Save' }).click()
  await expect(row).not.toContainText(`${own} 2`)

  await menu(page, row, 'Delete')
  await expect(dialog(page)).toContainText('automatic category again')
  await dialog(page).getByRole('button', { name: 'Delete', exact: true }).click()
  await expect(row).toHaveCount(0)
  await expect(page.getByText('einkauf demo tankstelle')).toHaveCount(0)
  expect(await categoriesOf(page, 'Demo Tankstelle')).toEqual([await builtIn(page, 'mobility')])
})

test('own left and rules right, built-in groups below; on the phone own, rules, built-in', async ({ page }) => {
  const boxes = async () => {
    await page.goto('/categories')
    const names = ['Your categories', 'Rules', 'Built in: Expenses', 'Built in: Income', 'Built in: Transfers & saving']
    return Promise.all(names.map(async name => (await page.getByRole('heading', { name, exact: true }).boundingBox())!))
  }
  await page.setViewportSize({ width: 1440, height: 900 })
  const [own, rules, ...builtIns] = await boxes()
  expect(rules!.y).toBe(own!.y)
  expect(rules!.x).toBeGreaterThan(own!.x)
  expect(new Set(builtIns.map(b => b.y)).size).toBe(1)
  expect(new Set(builtIns.map(b => b.x)).size).toBe(3)

  await page.setViewportSize({ width: 768, height: 900 })
  const tablet = (await boxes()).slice(2)
  expect(new Set(tablet.map(b => b.x)).size).toBe(2)

  await page.setViewportSize({ width: 375, height: 800 })
  const phone = await boxes()
  expect(phone.map(b => b.y)).toEqual([...phone.map(b => b.y)].sort((a, b) => a - b))
  expect(new Set(phone.map(b => b.x)).size).toBe(1)
})

test('rename a built-in category and reset it', async ({ page }) => {
  await page.goto('/categories')
  await page.waitForLoadState('networkidle')
  const row = page.getByTestId(`category-row-${await builtIn(page, 'education')}`)
  await menu(page, row, 'Rename')
  await row.getByRole('textbox').fill('Learning')
  await row.getByRole('button', { name: 'Save' }).click()
  await expect(row).toContainText('Learning')
  await menu(page, row, 'Default name')
  await expect(row).toContainText('Education')
})
