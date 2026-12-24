import { expect, test, type Page } from '@playwright/test'
import { accountsOf, answerTan, connectDemo, connectionId, dialog, startSync } from './demo'

const run = Date.now()
const login = `fc-${run}`.replace(/0/g, 'x')
const label = `Demo ${login}`

test.describe.configure({ mode: 'serial', timeout: 90_000 })

type Item = { account_id: number, name: string, next_date: string, dismissed: boolean, direction: string, monthly_amount: string }
type Forecast = {
  month_ends: { balance: string }[], upcoming: { date: string, name: string, account_id: number }[], everyday_per_day: string
}

const euro = (amount: string | number) =>
  new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'EUR' }).format(Number(amount)).replace('-', '−')
const get = async <T>(page: Page, url: string): Promise<T> => (await page.request.get(url)).json()
const open = async (page: Page, url: string) => {
  await page.goto(url)
  await page.waitForLoadState('networkidle')
}

// Own rows only: other demo connections may exist.
let giro = 0
const link = (name: string) => `a[href="/transactions?account=${giro}&q=${name.replaceAll(' ', '+')}"]`
const row = (page: Page, name: string) => page.getByTestId('contract-row').filter({ has: page.locator(link(name)) })
const own = async (page: Page) =>
  (await get<{ items: Item[] }>(page, '/api/recurring')).items.filter(i => i.account_id === giro)

test.afterAll(async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL })
  const id = await connectionId(page, label)
  if (id) await page.request.delete(`/api/connections/${id}`, { data: {} })
  await page.close()
})

test('contracts are detected and linked to their transactions', async ({ page }) => {
  await connectDemo(page, login, label)
  await startSync(page, label, '1234')
  await answerTan(page)
  await expect(dialog(page).getByText(/5 accounts/)).toBeVisible()
  giro = (await accountsOf(page, label)).find(a => a.bank_name === 'Girokonto')!.id

  await open(page, '/contracts')
  for (const name of ['Demo Arbeitgeber GmbH', 'Demo Hausverwaltung', 'Demo Streaming', 'Demo Stadtwerke']) {
    await expect(row(page, name)).toContainText('monthly')
  }
  await expect(row(page, 'Demo Hausverwaltung')).toContainText(euro(-820))
  // The column is headed "Due": the cell is the date alone, unless it is overdue.
  const due = (await own(page)).find(i => i.name === 'Demo Hausverwaltung')!.next_date
  const date = due.split('-').reverse().join('/')
  const overdue = due < new Date().toLocaleDateString('sv-SE')
  await expect(row(page, 'Demo Hausverwaltung').getByRole('cell', { name: overdue ? `due since ${date}` : date, exact: true })).toBeVisible()

  const items = (await get<{ items: Item[] }>(page, '/api/recurring')).items
  const cents = items.filter(i => !i.dismissed && i.direction === 'out')
    .reduce((sum, i) => sum + Math.round(Number(i.monthly_amount) * 100), 0)
  await expect(page.getByTestId('total-expenses').getByText(euro(-cents / 100), { exact: true })).toBeVisible()

  await row(page, 'Demo Streaming').getByRole('link').click()
  await expect(page).toHaveURL(`/transactions?account=${giro}&q=Demo+Streaming`)
  await expect(page.getByTestId('tx-row').first()).toContainText('Demo Streaming')
})

test('a contract can be dismissed and restored', async ({ page }) => {
  giro = (await accountsOf(page, label)).find(a => a.bank_name === 'Girokonto')!.id
  await open(page, '/contracts')
  await row(page, 'Demo Streaming').getByRole('button', { name: 'Actions for Demo Streaming' }).click()
  await page.getByRole('menuitem', { name: 'Not a contract' }).click()
  await expect(row(page, 'Demo Streaming')).toHaveCount(0)
  await page.reload()
  await page.waitForLoadState('networkidle')
  await expect(row(page, 'Demo Streaming')).toHaveCount(0)
  expect((await own(page)).find(i => i.name === 'Demo Streaming')!.dismissed).toBe(true)

  const section = page.getByTestId('contracts-dismissed')
  await section.locator('summary').click()
  await section.locator('li', { has: page.locator(link('Demo Streaming')) })
    .getByRole('button', { name: 'Restore' }).click()
  await expect(row(page, 'Demo Streaming')).toBeVisible()
  expect((await own(page)).find(i => i.name === 'Demo Streaming')!.dismissed).toBe(false)
})

test('the forecast matches the API and the overview links to it', async ({ page }) => {
  giro = (await accountsOf(page, label)).find(a => a.bank_name === 'Girokonto')!.id
  const forecast = await get<Forecast>(page, '/api/forecast')
  expect(forecast.month_ends).toHaveLength(4)

  await open(page, '/')
  await expect(page.getByTestId('month-end-forecast')).toContainText(euro(forecast.month_ends[0]!.balance))
  await page.getByTestId('month-end-forecast').click()
  await expect(page).toHaveURL('/forecast')

  await expect(page.getByTestId('month-end')).toHaveText(forecast.month_ends.map(m => euro(m.balance)))
  await expect(page.getByTestId('everyday')).toContainText(euro(forecast.everyday_per_day))
  await expect(page.getByTestId('balance-chart')).toBeVisible()
  await expect(page.getByTestId('upcoming-row')).toHaveCount(forecast.upcoming.length)
  // Only the last payment of a day carries the balance after it.
  const days = new Set(forecast.upcoming.map(u => u.date)).size
  await expect(page.getByTestId('upcoming-row').locator('td:last-child', { hasText: '€' })).toHaveCount(days)

  const rent = (await own(page)).find(i => i.name === 'Demo Hausverwaltung')!
  if (Date.parse(rent.next_date) - Date.now() <= 29 * 86_400_000) {
    await expect(page.getByTestId('upcoming-row').filter({ hasText: 'Demo Hausverwaltung' }).first()).toBeVisible()
  }
})

test('a balance below zero warns and shows the zero line', async ({ page }) => {
  const real = await get<Record<string, unknown>>(page, '/api/forecast')
  // Client-side navigation fetches in the browser, where the answer can be replaced.
  await page.route('**/api/forecast', route => route.fulfill({
    json: {
      ...real,
      points: [{ date: '2026-12-30', balance: '10.00' }, { date: '2026-12-31', balance: '-20.00' }]
    }
  }))
  await open(page, '/contracts')
  await page.getByRole('link', { name: 'Forecast', exact: true }).click()
  await expect(page.getByTestId('negative-warning')).toContainText('31/12/2026')
  await expect(page.getByTestId('zero-line')).toBeAttached()
})

test('incoming money on the board is green, except on the amber row', async ({ page }) => {
  const real = await get<Record<string, unknown>>(page, '/api/forecast')
  const upcoming = ['2000.00', '5.00', '-30.00'].map((amount, i) =>
    ({ date: `2026-12-${28 + i}`, name: `Payment ${i}`, account_id: 0, amount }))
  await page.route('**/api/forecast', route => route.fulfill({ json: { ...real, upcoming } }))
  await open(page, '/contracts')
  await page.getByRole('link', { name: 'Forecast', exact: true }).click()
  const amounts = page.getByTestId('upcoming-row').locator('td:nth-child(4)')
  await expect(amounts).toHaveCount(3)
  await expect(amounts.nth(0)).not.toHaveClass(/text-pos/)
  await expect(amounts.nth(1)).toHaveClass(/text-pos/)
  await expect(amounts.nth(2)).not.toHaveClass(/text-pos/)
})

test('the overview survives a failing forecast', async ({ page }) => {
  await page.route('**/api/forecast', route => route.fulfill({ status: 500, json: {} }))
  await open(page, '/categories')
  await page.getByRole('link', { name: 'Overview', exact: true }).click()
  await expect(page.getByTestId('balance-total')).toBeVisible()
  await expect(page.getByTestId('month-end-forecast')).toHaveCount(0)
  await expect(page.getByTestId('block-month_end')).toContainText('Could not be loaded.')
})

test.describe('small screens', () => {
  test.use({ viewport: { width: 375, height: 740 } })
  test('the menu opens, navigates and closes; no page scrolls sideways', async ({ page }) => {
    await open(page, '/')
    // By test id: while the sheet is open the button behind it is hidden from assistive technology.
    const menu = page.getByTestId('nav-more')
    // In the sheet only: the board on the overview links to the forecast too.
    const forecast = page.getByRole('dialog').getByRole('link', { name: 'Forecast', exact: true })
    await expect(menu).toHaveAttribute('aria-expanded', 'false')
    await expect(forecast).toHaveCount(0)
    await menu.click()
    await expect(menu).toHaveAttribute('aria-expanded', 'true')
    await forecast.click()
    await expect(page).toHaveURL('/forecast')
    await expect(menu).toHaveAttribute('aria-expanded', 'false')
    await expect(forecast).toHaveCount(0)

    for (const path of ['/', '/forecast', '/contracts', '/depot']) {
      await open(page, path)
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
    }
  })
})
