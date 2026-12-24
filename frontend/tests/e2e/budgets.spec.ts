import { expect, test, type Locator, type Page } from '@playwright/test'
import { accountsOf, answerTan, connectDemo, connectionId, dialog, settled, startSync } from './demo'

// Budgets and goals are global to the database: everything created here is removed again in afterAll.
const run = Date.now()
const login = `bud-${run}`.replace(/0/g, 'x')
const label = `Demo ${login}`
const savings = `Tagesgeld ${login}`
const manual = `Urlaub ${run}`
const linked = `Notgroschen ${run}`

test.describe.configure({ mode: 'serial', timeout: 90_000 })

type Total = { category_id: number | null, side: string, total: string }
type Budget = { category_id: number, spent: string }
type Goal = { id: number, name: string }

const euro = (amount: string | number) =>
  new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'EUR' }).format(Number(amount)).replace('-', '−')
const get = async (page: Page, url: string) => (await page.request.get(url)).json()
const remove = (page: Page, url: string) => page.request.delete(url, { data: {} })
const open = async (page: Page, url: string) => {
  await page.goto(url)
  await page.waitForLoadState('networkidle')
}

// The category with the most spending last month, and that month.
let category: number
let name: string
let month: string

const row = (page: Page) => page.getByTestId(`budget-${category}`)
const spent = async (page: Page): Promise<string> =>
  (await get(page, `/api/budgets?month=${month}`)).items.find((i: Budget) => i.category_id === category).spent

// Change and remove sit in the row's "..." menu, named after the row.
async function act(page: Page, scope: Locator, rowName: string, action: string) {
  await scope.getByRole('button', { name: `Actions for ${rowName}` }).click()
  await page.getByRole('menuitem', { name: action, exact: true }).click()
}
async function fill(page: Page, field: string, value: string) {
  await dialog(page).getByLabel(field).fill(value)
}
async function save(page: Page) {
  await dialog(page).getByRole('button', { name: 'Save' }).click()
  await expect(dialog(page)).toHaveCount(0)
}
async function goal(page: Page, goalName: string) {
  const goals: Goal[] = await get(page, '/api/goals')
  return page.getByTestId(`goal-${goals.find(g => g.name === goalName)!.id}`)
}

test.afterAll(async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL })
  if (category) await remove(page, `/api/budgets/${category}`)
  for (const g of (await get(page, '/api/goals') as Goal[]).filter(g => [manual, linked].includes(g.name))) {
    await remove(page, `/api/goals/${g.id}`)
  }
  const id = await connectionId(page, label)
  if (id) await remove(page, `/api/connections/${id}`)
  await page.close()
})

test('add and change a budget, over budget is said in words', async ({ page }) => {
  await connectDemo(page, login, label)
  await startSync(page, label, '1234')
  await answerTan(page)
  await expect(dialog(page).getByText(/5 accounts/)).toBeVisible()

  const { months } = await get(page, '/api/overview/months?months=12')
  month = months.at(-2).month
  const { items } = await get(page, `/api/overview/categories?month=${month}`)
  const top = (items as Total[]).find(i => i.side === 'expense' && i.category_id !== null)!
  category = top.category_id!
  await remove(page, `/api/budgets/${category}`)

  await open(page, `/budgets?month=${month}`)
  await page.getByRole('button', { name: 'Add budget' }).click()
  await dialog(page).getByRole('combobox').click()
  // The options are sorted by name, so the category is found by its translated name.
  const categories: { id: number, key: string | null, name: string | null }[] = await get(page, '/api/categories')
  const chosen = categories.find(c => c.id === category)!
  const en = (await import('../../i18n/locales/en.json', { with: { type: 'json' } })).default
  name = chosen.name ?? en.category[chosen.key as keyof typeof en.category]
  await page.getByRole('option', { name, exact: true }).click()
  await fill(page, 'Amount per month', 'viel')
  await expect(dialog(page)).toContainText('Enter an amount above 0')
  await expect(dialog(page).getByRole('button', { name: 'Save' })).toBeDisabled()
  // German input in the English interface.
  await fill(page, 'Amount per month', '100.000,00')
  await save(page)
  await expect(row(page)).toContainText(`${euro(await spent(page))} of ${euro(100000)} spent`)
  await expect(row(page)).toContainText(' left')
  await expect(row(page)).not.toContainText('over budget')

  await act(page, row(page), name, 'Change')
  await expect(dialog(page).getByLabel('Amount per month')).toHaveValue('100000.00')
  await fill(page, 'Amount per month', '0.01')
  await save(page)
  const over = euro(Number(await spent(page)) - 0.01)
  await expect(row(page)).toContainText(`${over} over budget`)
  await expect(row(page).getByRole('progressbar', { name })).toHaveAttribute('aria-valuenow', '100')
  await expect(row(page).getByRole('progressbar', { name })).toHaveAttribute('aria-valuetext', /over budget/)

  // What is left stands beside the name in a wide row and under it in a narrow one.
  const below = async () => {
    const title = (await row(page).getByRole('link', { name, exact: true }).boundingBox())!
    const rest = (await row(page).getByText(`${over} over budget`, { exact: true }).boundingBox())!
    return rest.y >= title.y + title.height - 1
  }
  expect(await below()).toBe(false)
  await page.setViewportSize({ width: 375, height: 800 })
  expect(await below()).toBe(true)
})

test('the overview shows the budget and the name leads to the transactions', async ({ page }) => {
  await open(page, `/?month=${month}`)
  const block = page.getByTestId('budget-block')
  await expect(block).toContainText('over budget')
  await block.getByRole('link', { name, exact: true }).click()
  await expect(page).toHaveURL(new RegExp(`/transactions\\?category=${category}&from=${month}-01&to=${month}-`))

  await open(page, `/?month=${month}`)
  await block.getByRole('link', { name: 'All budgets' }).click()
  await expect(page).toHaveURL(`/budgets?month=${month}`)
  await row(page).getByRole('link', { name, exact: true }).click()
  await expect(page).toHaveURL(new RegExp(`/transactions\\?category=${category}&from=${month}-01`))
})

// The page renders on the server, so a mocked answer needs a client-side navigation.
for (const [title, answer] of [
  ['without budgets', { json: { currency: 'EUR', other_currencies: [], month: '2026-01', items: [], amount: '0', spent: '0', remaining: '0' } }],
  ['when budgets cannot be loaded', { status: 500, json: {} }]
] as const) {
  test(`the overview works ${title}`, async ({ page }) => {
    await page.route('**/api/budgets*', route => route.fulfill(answer))
    await open(page, '/connections')
    await page.getByRole('link', { name: 'Overview', exact: true }).click()
    await expect(page.getByTestId('balance-total')).toBeVisible()
    await expect(page.getByTestId('budget-block')).toHaveCount(0)
    await expect(page.getByRole('alert')).toHaveCount(0)
  })
}

// The page renders on the server, so a mocked answer needs a client-side navigation.
test('the sums are tiles, over budget in words; empty lists offer the action', async ({ page }) => {
  const sums = { currency: 'EUR', other_currencies: [], month: '2026-01', amount: '100.00', spent: '106.81', remaining: '-6.81' }
  let items = [{ category_id: category, amount: '100.00', spent: '106.81', remaining: '-6.81' }]
  await page.route('**/api/budgets*', route => route.fulfill({ json: { ...sums, items } }))
  await page.route('**/api/goals', route => route.fulfill({ json: [] }))
  const visit = async () => {
    await open(page, '/connections')
    await page.getByRole('link', { name: 'Budgets & goals', exact: true }).click()
  }

  await visit()
  const tiles = page.getByTestId('budget-sum')
  await expect(tiles).toContainText('€100.00')
  await expect(tiles).toContainText('€106.81')
  await expect(tiles.getByRole('heading', { name: 'Over budget' })).toBeVisible()
  await expect(tiles).toContainText('€6.81')
  await expect(page.getByText('No savings goals yet.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Add goal' })).toBeVisible()

  items = []
  await visit()
  await expect(page.getByText('No budgets yet.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Add budget' })).toBeVisible()
  await expect(tiles).toHaveCount(0)
})

test('goals: by hand and from an account, one goal per account, delete', async ({ page }) => {
  const account = (await accountsOf(page, label)).find(a => a.bank_name === 'Tagesgeld')!
  // Every demo connection names its accounts alike: rename to pick this run's.
  await page.request.patch(`/api/accounts/${account.id}`, { data: { display_name: savings } })

  await open(page, '/budgets')
  await page.getByRole('button', { name: 'Add goal' }).click()
  await fill(page, 'Name', manual)
  await fill(page, 'Target amount', '1,000.00')
  await fill(page, 'Saved so far', '250,50')
  await save(page)
  const byHand = await goal(page, manual)
  await expect(byHand).toContainText('€250.50 of €1,000.00 saved')
  await expect(byHand.getByRole('progressbar', { name: manual })).toHaveAttribute('aria-valuenow', '25')

  await act(page, byHand, manual, 'Change')
  await fill(page, 'Saved so far', '1000')
  await save(page)
  await expect(byHand).toContainText('Goal reached')

  const addLinked = async (goalName: string) => {
    await page.getByRole('button', { name: 'Add goal' }).click()
    await fill(page, 'Name', goalName)
    await fill(page, 'Target amount', '1000000')
    await fill(page, 'Target date (optional)', '2099-12-31')
    await dialog(page).getByRole('combobox').click()
    await page.getByRole('option', { name: savings, exact: true }).click()
    await expect(dialog(page).getByLabel('Saved so far')).toHaveCount(0)
  }
  await addLinked(linked)
  await save(page)
  const fromAccount = await goal(page, linked)
  await expect(fromAccount).toContainText(`Account: ${savings}`)
  await expect(fromAccount).toContainText('needed per month')
  await expect(fromAccount).toContainText('By 31/12/2099')

  await addLinked(`${linked} 2`)
  await dialog(page).getByRole('button', { name: 'Save' }).click()
  await expect(dialog(page)).toContainText('already belongs to another savings goal')
  await page.keyboard.press('Escape')
  await expect(dialog(page)).toHaveCount(0)

  await act(page, byHand, manual, 'Delete')
  await expect(dialog(page)).toContainText(manual)
  await dialog(page).getByRole('button', { name: 'Delete', exact: true }).click()
  await expect(byHand).toHaveCount(0)
})

test.describe('small screens', () => {
  test.use({ viewport: { width: 375, height: 740 } })
  test('no sideways scrolling', async ({ page }) => {
    for (const url of [`/budgets?month=${month}`, `/?month=${month}`]) {
      await open(page, url)
      await expect(page.getByRole('progressbar').first()).toBeVisible()
      expect(await page.evaluate(() => document.documentElement.scrollWidth), url).toBeLessThanOrEqual(375)
    }
  })

  test('the dialogs\' submit buttons take the full width', async ({ page }) => {
    await open(page, `/budgets?month=${month}`)
    for (const add of ['Add budget', 'Add goal']) {
      await page.getByRole('button', { name: add }).click()
      await settled(dialog(page))
      const form = (await dialog(page).locator('form').boundingBox())!
      const button = (await dialog(page).getByRole('button', { name: 'Save' }).boundingBox())!
      expect(button.width, add).toBeCloseTo(form.width, 0)
      await page.keyboard.press('Escape')
      await expect(dialog(page)).toHaveCount(0)
    }
  })
})

test('a budget can be removed', async ({ page }) => {
  await open(page, `/budgets?month=${month}`)
  await act(page, row(page), name, 'Remove')
  await expect(row(page)).toHaveCount(0)
})
