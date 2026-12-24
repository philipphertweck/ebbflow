import { expect, test, type Page } from '@playwright/test'
import { DEFAULT_BLOCKS, type DashboardBlock } from '../../app/utils/dashboard'
import { accountsOf, answerTan, connectDemo, connectionId, dialog, startSync } from './demo'

const run = Date.now()
const login = `ovw-${run}`.replace(/0/g, 'x')
const label = `Demo ${login}`

test.describe.configure({ mode: 'serial', timeout: 90_000 })

type Month = { month: string, income: string, expenses: string, net: string }
type Total = { category_id: number | null, side: string, total: string, count: number }

const euro = (amount: string | number) =>
  new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'EUR' }).format(Number(amount)).replace('-', '−')
const get = async (page: Page, url: string) => (await page.request.get(url)).json()

// Totals are global (other demo connections may exist), so expectations come from the API.
async function expectTiles(page: Page, month: Month) {
  await expect(page.getByTestId('tile-expenses')).toHaveText(euro(month.expenses))
  await expect(page.getByTestId('tile-spent')).toContainText(`of ${euro(month.income)} income, ${euro(month.net)} left over`)
}

// The month bars are not part of the default layout.
const layout = async (page: Page, blocks: DashboardBlock[]) =>
  expect((await page.request.put('/api/dashboard', { data: { blocks } })).status()).toBe(200)

test.afterAll(async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL })
  await layout(page, DEFAULT_BLOCKS)
  const id = await connectionId(page, label)
  if (id) await page.request.delete(`/api/connections/${id}`, { data: {} })
  await page.close()
})

test('shows balance and month, and switching the month changes the numbers', async ({ page }) => {
  await connectDemo(page, login, label)
  await startSync(page, label, '1234')
  await answerTan(page)
  await expect(dialog(page).getByText(/5 accounts/)).toBeVisible()
  expect(await accountsOf(page, label)).toHaveLength(5)

  const { months }: { months: Month[] } = await get(page, '/api/overview/months?months=12')
  const { points }: { points: { balance: string }[] } = await get(page, '/api/overview/balances?days=365')
  const [previous, current] = months.slice(-2) as [Month, Month]

  await layout(page, [...DEFAULT_BLOCKS, { type: 'spent', width: 's' }, { type: 'months', width: 'l' }])
  await page.goto('/')
  await page.waitForLoadState('networkidle')
  await expect(page.getByTestId('balance-total')).toHaveText(euro(points.at(-1)!.balance))
  await expectTiles(page, current)
  await expect(page.getByRole('button', { name: 'Next month' })).toBeDisabled()

  await page.getByTestId('block-balance_history').getByTestId('balance-chart').focus()
  await page.keyboard.press('End')
  await expect(page.getByTestId('balance-tooltip')).toContainText(euro(points.at(-1)!.balance))

  await page.getByRole('button', { name: 'Previous month' }).click()
  await expect(page).toHaveURL(`/?month=${previous.month}`)
  await expectTiles(page, previous)
  await expect(page.getByTestId(`month-${previous.month}`)).toHaveAttribute('aria-pressed', 'true')
  await page.reload()
  await expectTiles(page, previous)
  await page.getByTestId(`month-${current.month}`).click()
  await expect(page).toHaveURL('/')
  await expectTiles(page, current)
})

test('a category leads to its transactions, and Back returns to the month', async ({ page }) => {
  const { months }: { months: Month[] } = await get(page, '/api/overview/months?months=12')
  const month = months.at(-2)!.month
  const { items }: { items: Total[] } = await get(page, `/api/overview/categories?month=${month}`)
  const top = items.find(i => i.side === 'expense' && i.category_id !== null)!

  await page.goto(`/?month=${month}`)
  await page.waitForLoadState('networkidle')
  await page.getByTestId(`total-expense-${top.category_id}`).click()
  await expect(page).toHaveURL(new RegExp(`/transactions\\?category=${top.category_id}&from=${month}-01&to=${month}-`))
  await expect(page.getByText(new RegExp(`of ${top.count}$`))).toBeVisible()

  const query = new URL(page.url()).searchParams
  const list: { items: { amount: string }[] } = await get(
    page, `/api/transactions?limit=200&category_id=${top.category_id}&date_from=${query.get('from')}&date_to=${query.get('to')}`)
  const sum = list.items.reduce((s, t) => s - Math.round(Number(t.amount) * 100), 0) / 100
  expect(sum).toBe(Number(top.total))

  await page.goBack()
  await expect(page).toHaveURL(`/?month=${month}`)
})

test('search and date filters work and survive a reload', async ({ page }) => {
  await page.goto('/transactions?category=bogus&from=2026-13-99')
  await page.waitForLoadState('networkidle')
  await expect(page.getByRole('button', { name: 'Reset all' })).toHaveCount(0)

  await page.getByRole('searchbox').fill('demo kino')
  await expect(page).toHaveURL('/transactions?q=demo+kino')
  const rows = page.getByTestId('tx-row')
  await expect(rows.first()).toContainText('Demo Kino')
  await expect(rows.filter({ hasNotText: 'Demo Kino' })).toHaveCount(0)
  await page.getByRole('button', { name: /^Filter( \(\d+\))?$/ }).click()
  await page.getByLabel('From', { exact: true }).fill('2020-01-01')
  await expect(page).toHaveURL(/from=2020-01-01/)

  await page.reload()
  await page.waitForLoadState('networkidle')
  await expect(page.getByRole('searchbox')).toHaveValue('demo kino')
  await page.getByRole('button', { name: /^Filter( \(\d+\))?$/ }).click()
  await expect(page.getByLabel('From', { exact: true })).toHaveValue('2020-01-01')
  await expect(rows.filter({ hasNotText: 'Demo Kino' })).toHaveCount(0)

  await page.getByRole('button', { name: 'Reset all' }).click()
  await expect(page).toHaveURL('/transactions')
  await expect(page.getByRole('searchbox')).toHaveValue('')
})
