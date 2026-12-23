import { expect, test, type Page } from '@playwright/test'
import { DEFAULT_BLOCKS, type DashboardBlock } from '../../app/utils/dashboard'
import { accountsOf, answerTan, connectDemo, connectionId, dialog, startSync } from './demo'

// The layout is one row for the whole database: every test sets its own, and the default is restored.
const run = Date.now()
const login = `db-${run}`.replace(/0/g, 'x')
const label = `Demo ${login}`

test.describe.configure({ mode: 'serial', timeout: 90_000 })

const NAMES = {
  month_end: 'Expected at month end', net_worth: 'Total balance', spent: 'Spent', goals: 'Savings goals'
}
const put = async (page: Page, blocks: DashboardBlock[]) =>
  expect((await page.request.put('/api/dashboard', { data: { blocks } })).status()).toBe(200)
const stored = async (page: Page): Promise<DashboardBlock[]> =>
  (await (await page.request.get('/api/dashboard')).json()).blocks
const open = async (page: Page) => {
  await page.goto('/')
  await page.waitForLoadState('networkidle')
}
// The blocks as they are shown, in reading order.
const shown = (page: Page) => page.locator('[data-testid^="block-"]')
  .evaluateAll(cells => cells.map(c => c.getAttribute('data-testid')!.slice('block-'.length)))
// Waits for the other page: the load state says nothing about a client-side navigation.
const leave = async (page: Page) => {
  await page.getByRole('link', { name: 'Categories', exact: true }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Categories' })).toBeVisible()
}
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const scrollWidth = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth)
const THREE: DashboardBlock[] = [
  { type: 'net_worth', width: 's' }, { type: 'spent', width: 's' }, { type: 'month_end', width: 'l' }
]

test.afterAll(async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL })
  await put(page, DEFAULT_BLOCKS)
  const id = await connectionId(page, label)
  if (id) await page.request.delete(`/api/connections/${id}`, { data: {} })
  await page.close()
})

test('every block shows data or says what is missing, each request made once', async ({ page }) => {
  await connectDemo(page, login, label)
  await startSync(page, label, '1234')
  await answerTan(page)
  await expect(dialog(page).getByText(/5 accounts/)).toBeVisible()
  expect(await accountsOf(page, label)).toHaveLength(5)

  const types = ['month_end', 'net_worth', 'spent', 'upcoming', 'categories', 'balance_history', 'months', 'budgets',
    'goals', 'subscriptions', 'insurances', 'contracts', 'depot', 'capital_income', 'recent', 'uncategorized', 'per_day',
    'balance_ahead'] as const
  await put(page, types.map(type => ({
    type,
    width: DEFAULT_BLOCKS.find(b => b.type === type)?.width ?? (['months'].includes(type) ? 'l' : 'm')
  })))
  const logs: string[] = []
  const errors: string[] = []
  page.on('console', m => logs.push(m.text()))
  page.on('pageerror', e => errors.push(e.message))
  await open(page)
  expect(await shown(page)).toEqual([...types])
  await expect(page.getByText('Could not be loaded.')).toHaveCount(0)
  await expect(page.getByTestId('tile-contracts')).toContainText(/\d+ contracts?.*€.*per month/)
  await expect(page.getByTestId('tile-depot')).toContainText('€')
  await expect(page.getByTestId('recent-list').getByRole('listitem')).toHaveCount(5)
  const { total } = await (await page.request.get('/api/transactions?uncategorized=true&limit=1')).json()
  await expect(page.getByTestId('tile-uncategorized')).toContainText(total.toLocaleString('en-GB'))
  await expect(page.getByTestId('block-categories').getByTestId('category-icon').first()).toBeVisible()
  await page.getByTestId('tile-uncategorized').click()
  await expect(page).toHaveURL('/transactions?category=none')
  expect(logs.filter(l => l.includes('Hydration'))).toEqual([])
  expect(errors).toEqual([])
})

test('only the shown blocks ask for data', async ({ page }) => {
  await put(page, [{ type: 'goals', width: 's' }])
  await open(page)
  const paths: string[] = []
  page.on('request', r => paths.push(new URL(r.url()).pathname))
  // Client-side navigation fetches in the browser, where the requests can be seen.
  await leave(page)
  paths.length = 0
  await page.getByRole('link', { name: 'Overview', exact: true }).click()
  await expect(page.getByTestId('block-goals')).toBeVisible()
  const asked = () => paths.filter(p => p.startsWith('/api/') && !/health|auth|_nuxt_icon/.test(p)).sort()
  await expect.poll(asked).toEqual(['/api/accounts', '/api/dashboard', '/api/goals', '/api/overview/months'])
})

test('a changed layout is saved and shown on the phone too', async ({ page, browser }) => {
  await put(page, THREE)
  await open(page)
  await button(page, 'Customize').click()
  // The links of the blocks cannot be used while editing.
  await page.getByTestId('tile-spent').click({ force: true })
  await expect(page).toHaveURL('/')
  await expect(page.getByTestId('tile-spent').locator('xpath=..')).toHaveAttribute('inert')

  await button(page, `Move ${NAMES.month_end} earlier`).click()
  await page.getByRole('combobox', { name: `Width of ${NAMES.net_worth}` }).click()
  await page.getByRole('option', { name: 'Medium' }).click()
  await button(page, `Remove ${NAMES.spent}`).click()
  await page.getByTestId('add-block').click()
  await dialog(page).getByTestId('add-recent').click()
  await expect(page.getByTestId('recent-list')).toBeVisible()
  // Nothing is stored before "Done".
  expect(await stored(page)).toEqual(THREE)
  await button(page, 'Done').click()
  await expect(button(page, 'Customize')).toBeVisible()
  const saved = [{ type: 'net_worth', width: 'm' }, { type: 'month_end', width: 'l' }, { type: 'recent', width: 'm' }]
  expect(await stored(page)).toEqual(saved)

  const phone = await browser.newContext({ viewport: { width: 375, height: 740 }, storageState: await page.context().storageState() })
  const other = await phone.newPage()
  await open(other)
  expect(await shown(other)).toEqual(saved.map(b => b.type))
  await phone.close()
})

test('mouse drag, cancel and restore default', async ({ page }) => {
  await put(page, THREE)
  await open(page)
  await button(page, 'Customize').click()
  await page.getByTestId('block-month_end').getByTestId('drag-handle')
    .dragTo(page.getByTestId('block-net_worth'))
  expect(await shown(page)).toEqual(['month_end', 'net_worth', 'spent'])
  await button(page, 'Cancel').click()
  expect(await shown(page)).toEqual(['net_worth', 'spent', 'month_end'])
  expect(await stored(page)).toEqual(THREE)

  await button(page, 'Customize').click()
  await button(page, 'Restore default').click()
  expect(await shown(page)).toEqual(DEFAULT_BLOCKS.map(b => b.type))
  expect(await stored(page)).toEqual(THREE)
  await button(page, 'Done').click()
  await expect(button(page, 'Customize')).toBeVisible()
  expect(await stored(page)).toEqual(DEFAULT_BLOCKS)
})

test('everything works with the keyboard, and moves are announced', async ({ page }) => {
  await put(page, THREE)
  await open(page)
  const press = async (name: string) => {
    await button(page, name).focus()
    await page.keyboard.press('Enter')
  }
  await press('Customize')
  const later = button(page, `Move ${NAMES.net_worth} later`)
  await later.focus()
  await page.keyboard.press('Enter')
  await expect(page.getByTestId('announcement')).toHaveText(`${NAMES.net_worth}: position 2 of 3`)
  await expect(later).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(later).toBeFocused()
  await expect(later).toHaveAttribute('aria-disabled', 'true')
  await page.keyboard.press('Enter')
  expect(await shown(page)).toEqual(['spent', 'month_end', 'net_worth'])
  await press(`Remove ${NAMES.spent}`)
  await expect(page.getByTestId('announcement')).toHaveText(`${NAMES.spent} removed`)
  await expect(button(page, `Remove ${NAMES.month_end}`)).toBeFocused()
  await page.getByTestId('add-block').focus()
  await page.keyboard.press('Enter')
  await dialog(page).getByTestId('add-goals').focus()
  await page.keyboard.press('Enter')
  await expect(dialog(page)).toHaveCount(0)
  await press('Done')
  await expect(button(page, 'Customize')).toBeVisible()
  expect((await stored(page)).map(b => b.type)).toEqual(['month_end', 'net_worth', 'goals'])
})

test('a failed save keeps the edit mode and says so; leaving discards', async ({ page }) => {
  await put(page, THREE)
  await open(page)
  await page.route('**/api/dashboard', route => route.request().method() === 'PUT'
    ? route.fulfill({ status: 500, json: {} })
    : route.continue())
  await button(page, 'Customize').click()
  await button(page, `Remove ${NAMES.spent}`).click()
  await button(page, 'Done').click()
  await expect(page.getByRole('alert')).toContainText('The overview could not be saved')
  await expect(button(page, 'Done')).toBeVisible()
  expect(await shown(page)).toEqual(['net_worth', 'month_end'])
  await leave(page)
  await page.getByRole('link', { name: 'Overview', exact: true }).click()
  await expect(page.getByTestId('block-spent')).toBeVisible()
  await expect(button(page, 'Customize')).toBeVisible()
})

test('a failing block says so in its own field and can try again', async ({ page }) => {
  await put(page, [{ type: 'goals', width: 's' }, { type: 'net_worth', width: 's' }])
  let fails = true
  await page.route('**/api/goals', route => fails ? route.fulfill({ status: 500, json: {} }) : route.fulfill({ json: [] }))
  await page.goto('/categories')
  await page.waitForLoadState('networkidle')
  await page.getByRole('link', { name: 'Overview', exact: true }).click()
  await expect(page.getByTestId('block-goals')).toContainText('Could not be loaded.')
  await expect(page.getByTestId('balance-total')).toBeVisible()
  await expect(page.getByRole('alert')).toHaveCount(0)
  fails = false
  await page.getByTestId('block-goals').getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByTestId('block-goals')).toContainText('No savings goals yet.')
})

test('a narrow goals block shows the goal that is due first and counts the others', async ({ page }) => {
  const goal = (id: number, name: string, target_date: string | null) =>
    ({ id, name, target_date, currency: 'EUR', target: '2400.00', saved: '900.00', percent: 37, state: 'open', account_name: null })
  await put(page, [{ type: 'goals', width: 's' }])
  await page.route('**/api/goals', route => route.fulfill({
    json: [goal(1, 'Someday', null), goal(2, 'Later', '2031-01-01'), goal(3, 'Sooner', '2030-01-01')]
  }))
  await page.goto('/categories')
  await page.waitForLoadState('networkidle')
  await page.getByRole('link', { name: 'Overview', exact: true }).click()
  const block = page.getByTestId('block-goals')
  await expect(block).toContainText(/Sooner\s*€900.00\s*of €2,400.00 saved and 2 more goals/)
  await expect(block.getByRole('progressbar')).toHaveCount(0)
})

test('a row of blocks starts at one height while editing; on the phone Done stays in reach', async ({ page }) => {
  await put(page, DEFAULT_BLOCKS)
  await page.setViewportSize({ width: 1024, height: 800 })
  await open(page)
  await button(page, 'Customize').click()
  const top = async (type: string) =>
    (await page.getByTestId(`block-${type}`).locator(':scope > :last-child').boundingBox())!.y
  expect(await top('per_day')).toBe(await top('month_end'))
  expect(await top('net_worth')).toBe(await top('month_end'))

  await page.setViewportSize({ width: 375, height: 740 })
  await page.mouse.wheel(0, 1500)
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(500)
  const bar = (await page.getByRole('navigation').last().boundingBox())!
  for (const name of ['Done', 'Cancel']) {
    await expect(button(page, name)).toBeInViewport({ ratio: 1 })
    const box = (await button(page, name).boundingBox())!
    expect(box.y + box.height).toBeLessThanOrEqual(bar.y)
  }
  await button(page, 'Cancel').click()
})

test('text links in blocks can be tapped 20px off their middle on the phone', async ({ page }) => {
  await put(page, [{ type: 'recent', width: 'm' }])
  await page.setViewportSize({ width: 375, height: 740 })
  await open(page)
  const link = page.getByTestId('block-recent').getByRole('link', { name: 'Transactions' })
  const box = (await link.boundingBox())!
  for (const off of [-20, 20]) {
    expect(await link.evaluate((a, [x, y]) => a === document.elementFromPoint(x!, y!),
      [box.x + box.width / 2, box.y + box.height / 2 + off])).toBe(true)
  }
})

const euro = (amount: number) => new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'EUR' }).format(amount).replace('-', '−')
const get = async (page: Page, url: string) => (await page.request.get(url)).json()
const cents = (amount: string) => Math.round(Number(amount) * 100)

test('free per day, the curve to payday with its lowest point, and the budget ring', async ({ page }) => {
  const forecast: {
    start_balance: string, points: { date: string, balance: string }[], upcoming: { date: string, amount: string }[]
  } = await get(page, '/api/forecast')
  const past = await get(page, '/api/overview/balances?days=30&covered=true')
  // The solid line ends where the dashed one starts.
  expect(past.points.at(-1)).toEqual(forecast.points[0])

  const today = forecast.points[0]!.date
  const income = forecast.upcoming.filter(u => cents(u.amount) > 0)
  const salary = income.sort((a, b) => cents(b.amount) - cents(a.amount)).find(u => u.date > today)!
  const free = forecast.upcoming.filter(u => u.date < salary.date)
    .reduce((sum, u) => sum + cents(u.amount), cents(forecast.start_balance))
  const days = (Date.parse(salary.date) - Date.parse(today)) / 86_400_000
  const lowest = Math.min(...forecast.points.slice(0, days).map(p => cents(p.balance)))

  await put(page, [{ type: 'per_day', width: 's' }, { type: 'balance_ahead', width: 'xl' }, { type: 'budgets', width: 'm' }])
  const category = (await get(page, '/api/categories')).find((c: { key: string }) => c.key === 'groceries').id
  const had = (await get(page, '/api/budgets')).items.some((b: { category_id: number }) => b.category_id === category)
  if (!had) expect((await page.request.put(`/api/budgets/${category}`, { data: { amount: '100000' } })).status()).toBe(200)
  try {
    await open(page)
    await expect(page.getByTestId('per-day')).toHaveText(euro(Math.max(0, Math.floor(free / days)) / 100))
    const ahead = page.getByTestId('block-balance_ahead')
    await expect(ahead.getByTestId('estimated-line')).toBeAttached()
    await expect(ahead.getByTestId('chart-mark')).toHaveCount(2)
    await expect(ahead.getByTestId('chart-mark').first()).toContainText('Today')
    await expect(ahead.getByTestId('lowest')).toContainText(euro(lowest / 100))
    await expect(ahead).toContainText('estimated from today on')
    const ring = page.getByTestId('budget-block').getByRole('progressbar', { name: 'Total' })
    const budgets = await get(page, '/api/budgets')
    await expect(ring).toContainText(euro(Number(budgets.spent)))
    await expect(ring).toContainText(`of ${euro(Number(budgets.amount))}`)
    await expect(ring).toContainText(/\d+ days? left/)

    await page.goto('/forecast')
    await page.waitForLoadState('networkidle')
    const all = Math.min(...forecast.points.map(p => cents(p.balance)))
    await expect(page.getByTestId('lowest')).toContainText(euro(all / 100))
    await expect(page.getByTestId('estimated-line')).toBeAttached()
  } finally {
    if (!had) await page.request.delete(`/api/budgets/${category}`, { data: {} })
  }
})

test('subscriptions, insurances and contracts count and sum the regular expenses', async ({ page }) => {
  const categories: { id: number, key: string | null }[] = await (await page.request.get('/api/categories')).json()
  const id = (key: string) => categories.find(c => c.key === key)!.id
  const item = (category_id: number, monthly_amount: string, direction = 'out', dismissed = false) =>
    ({ category_id, monthly_amount, direction, dismissed, currency: 'EUR' })
  const fun = id('entertainment')
  await put(page, [{ type: 'subscriptions', width: 's' }, { type: 'insurances', width: 's' }, { type: 'contracts', width: 's' }])
  await page.route('**/api/recurring', route => route.fulfill({
    json: {
      items: [item(fun, '-10.10'), item(fun, '-0.20'), item(fun, '-99.00', 'out', true), item(fun, '50.00', 'in'),
        item(id('insurance'), '-112.40')]
    }
  }))
  await page.goto('/categories')
  await page.waitForLoadState('networkidle')
  await page.getByRole('link', { name: 'Overview', exact: true }).click()
  await expect(page.getByTestId('tile-subscriptions')).toContainText(/2 subscriptions\s*€10.30\s*per month/)
  await expect(page.getByTestId('tile-insurances')).toContainText(/1 insurance policy\s*€112.40\s*per month/)
  await expect(page.getByTestId('tile-contracts')).toContainText(/3 contracts\s*€122.70\s*per month/)
  await page.getByTestId('tile-subscriptions').click()
  await expect(page).toHaveURL('/contracts')
})

test('blocks without data say what is missing and link there', async ({ page }) => {
  await put(page, [{ type: 'goals', width: 's' }, { type: 'depot', width: 's' }, { type: 'subscriptions', width: 's' }])
  await page.route('**/api/goals', route => route.fulfill({ json: [] }))
  await page.route('**/api/positions', route => route.fulfill({ json: { accounts: [] } }))
  await page.route('**/api/recurring', route => route.fulfill({ json: { items: [] } }))
  await page.goto('/categories')
  await page.waitForLoadState('networkidle')
  await page.getByRole('link', { name: 'Overview', exact: true }).click()
  await expect(page.getByTestId('block-goals')).toContainText('No savings goals yet.')
  await expect(page.getByTestId('block-goals').getByRole('link')).toHaveAttribute('href', '/budgets')
  await expect(page.getByTestId('block-depot').getByRole('link')).toHaveAttribute('href', '/connections')
  await expect(page.getByTestId('block-subscriptions').getByRole('link')).toHaveAttribute('href', '/contracts')
})

test('an installation without accounts points to the connections and offers no customizing', async ({ page }) => {
  await page.route('**/api/accounts', route => route.fulfill({ json: [] }))
  await page.goto('/categories')
  await page.waitForLoadState('networkidle')
  await page.getByRole('link', { name: 'Overview', exact: true }).click()
  await expect(page.getByRole('link', { name: 'Go to Connections' })).toHaveAttribute('href', '/connections')
  await expect(button(page, 'Customize')).toHaveCount(0)
  await expect(shown(page)).resolves.toEqual([])
})

test('no sideways scrolling and 44px controls on the phone, also while editing', async ({ page }) => {
  await put(page, [...DEFAULT_BLOCKS, { type: 'spent', width: 's' }])
  await page.setViewportSize({ width: 375, height: 740 })
  await open(page)
  expect(await scrollWidth(page)).toBeLessThanOrEqual(375)
  await button(page, 'Customize').click()
  expect(await scrollWidth(page)).toBeLessThanOrEqual(375)
  for (const group of await page.getByRole('group', { name: NAMES.spent }).all()) {
    for (const control of [...await group.getByRole('button').all(), group.getByRole('combobox')]) {
      const box = (await control.boundingBox())!
      expect(box.height).toBeGreaterThanOrEqual(44)
      expect(box.width).toBeGreaterThanOrEqual(44)
      const tile = (await page.getByTestId('block-spent').boundingBox())!
      expect(box.x + box.width).toBeLessThanOrEqual(tile.x + tile.width + 1)
    }
  }
})
