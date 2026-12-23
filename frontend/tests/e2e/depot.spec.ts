import { expect, test, type Page } from '@playwright/test'
import { accountsOf, answerTan, connectDemo, connectionId, dialog, startSync } from './demo'

const login = `dp-${Date.now()}`.replace(/0/g, 'x')
const label = `Demo ${login}`

test.describe.configure({ mode: 'serial', timeout: 90_000 })

// Own depot only: other demo connections may exist.
const section = async (page: Page) =>
  page.getByTestId(`depot-${(await accountsOf(page, label)).find(a => a.kind === 'depot')!.id}`)
const open = async (page: Page, url: string) => {
  await page.goto(url)
  await page.waitForLoadState('networkidle')
}
// The page renders on the server, so a mocked answer needs a client-side navigation.
async function openMocked(page: Page, accounts: unknown[]) {
  await page.route('**/api/positions', route => route.fulfill({ json: { accounts } }))
  await open(page, '/connections')
  await page.getByRole('link', { name: 'Portfolio', exact: true }).click()
}

test.afterAll(async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL })
  const id = await connectionId(page, label)
  if (id) await page.request.delete(`/api/connections/${id}`, { data: {} })
  await page.close()
})

test('after a demo sync the positions, the loss and the total are shown', async ({ page }) => {
  await connectDemo(page, login, label)
  await startSync(page, label, '1234')
  await answerTan(page)
  await expect(dialog(page).getByText(/5 accounts/)).toBeVisible()

  await open(page, '/')
  await page.getByRole('link', { name: 'Portfolio', exact: true }).click()
  const depot = await section(page)
  // Sums of the demo's invented positions.
  await expect(depot.getByTestId('depot-total').getByText('€7,917.75', { exact: true })).toBeVisible()
  await expect(depot.getByTestId('depot-gain')).toContainText('+')
  const loss = depot.getByRole('row', { name: /Demo Solar AG/ })
  await expect(loss).toContainText('XF0000000002')
  await expect(loss).toContainText('-€349.80')
  await expect(loss).toContainText('-28.10%')
  await expect(depot.getByRole('row', { name: /Demo Staatsanleihen ETF/ })).toContainText('120.1234')
})

test.describe('small screens', () => {
  test.use({ viewport: { width: 375, height: 740 } })
  test('positions are a list without sideways scrolling', async ({ page }) => {
    await open(page, '/depot')
    const depot = await section(page)
    await expect(depot.getByRole('table')).toBeHidden()
    await expect(depot.getByTestId('position-item').filter({ hasText: 'Demo Solar AG' })).toContainText('-€349.80')
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
  })
})

test('a position without a price says so and the total is incomplete', async ({ page }) => {
  await openMocked(page, [{
    account_id: 1, name: 'Mock depot', value: null, cost: '100.00', gain: null, gain_percent: null,
    positions: [{
      account_id: 1, isin: 'XF0000000009', name: 'Mock AG', quantity: '1', average_price: '100', price: null,
      value: null, cost: '100.00', gain: null, gain_percent: null, as_of: '2026-12-22T10:00:00Z'
    }]
  }])
  const depot = page.getByTestId('depot-1')
  await expect(depot.getByTestId('depot-total').getByText('–', { exact: true })).toBeVisible()
  await expect(depot).toContainText('Incomplete: 1 position has no price.')
  await expect(depot.getByRole('row', { name: /Mock AG/ })).toContainText('No price')
  await expect(depot).not.toContainText('€0.00')
})

test('an empty portfolio points to the connections', async ({ page }) => {
  await openMocked(page, [])
  await expect(page.getByRole('link', { name: 'Go to Connections' })).toHaveAttribute('href', '/connections')
})

const mockDepot = {
  account_id: 1, name: 'Mock depot', value: '120.00', cost: '100.00', gain: '20.00', gain_percent: '20.00',
  positions: [{
    account_id: 1, isin: 'XF0000000009', name: 'Mock AG', quantity: '1', average_price: '100', price: '120',
    value: '120.00', cost: '100.00', gain: '20.00', gain_percent: '20.00', as_of: '2026-12-22T10:00:00Z'
  }]
}
const day = (ago: number) => new Date(Date.UTC(2026, 11, 22) - ago * 86_400_000).toISOString().slice(0, 10)
const history = (from: string) => ({
  json: {
    currency: 'EUR', other_currencies: [], complete_from: from,
    points: Array.from({ length: 365 }, (_, i) => ({ date: day(364 - i), balance: `${1000 + i}.00` }))
  }
})

test('the value curve starts at the first stored day and can show 3 months', async ({ page }) => {
  await page.route('**/api/overview/balances*', (route) => {
    expect(new URL(route.request().url()).searchParams.get('account_id')).toBe('1')
    return route.fulfill(history(day(200)))
  })
  await openMocked(page, [mockDepot])
  const chart = page.getByTestId('depot-1').getByRole('group', { name: 'Value of Mock depot over time' })
  await chart.focus()
  await page.keyboard.press('End')
  await expect(page.getByTestId('balance-tooltip')).toContainText('€1,364.00')
  await page.keyboard.press('Home')
  await expect(page.getByTestId('balance-tooltip')).toContainText('€1,164.00')

  await page.getByRole('button', { name: '3 months' }).click()
  await expect(page.getByRole('button', { name: '3 months' })).toHaveAttribute('aria-pressed', 'true')
  await chart.focus()
  await page.keyboard.press('Home')
  await expect(page.getByTestId('balance-tooltip')).toContainText('€1,273.00')
})

for (const [title, answer] of [
  ['with a single stored day', history(day(0))],
  ['when the history cannot be loaded', { status: 500, json: {} }]
] as const) {
  test(`no value curve ${title}`, async ({ page }) => {
    await page.route('**/api/overview/balances*', route => route.fulfill(answer))
    await openMocked(page, [mockDepot])
    await expect(page.getByTestId('depot-1').getByTestId('depot-total').getByText('€120.00', { exact: true })).toBeVisible()
    await page.waitForLoadState('networkidle')
    await expect(page.getByTestId('depot-history')).toHaveCount(0)
    await expect(page.getByRole('alert')).toHaveCount(0)
  })
}

// Only the form: starting a sync would contact Trade Republic.
test('Trade Republic can be chosen in the connect dialog', async ({ page }) => {
  await open(page, '/connections')
  await page.getByRole('button', { name: 'Connect a bank' }).click()
  await dialog(page).getByRole('combobox').click()
  await page.getByRole('option', { name: 'Trade Republic' }).click()
  await expect(dialog(page).getByLabel('Phone number')).toHaveAttribute('type', 'tel')
  await expect(dialog(page)).toContainText('never stored')
  await expect(dialog(page)).toContainText('unofficial')
  // The PIN is a secret: it is asked for in the sync dialog, not stored with the connection.
  await expect(dialog(page).getByLabel('PIN')).toHaveCount(0)
  await page.keyboard.press('Escape')
  await expect(dialog(page)).toHaveCount(0)
})
