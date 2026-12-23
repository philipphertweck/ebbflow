import { expect, test, type Page } from '@playwright/test'
import { accountsOf, answerTan, connectDemo, connectionId, dialog, startSync } from './demo'

const run = Date.now()
const login = `ci-${run}`.replace(/0/g, 'x')
const label = `Demo ${login}`
const csv = `Kapital ${run}`
// Long before the demo's history, so this run's CSV account is alone with its year.
const CSV_YEAR = 2011

test.describe.configure({ mode: 'serial', timeout: 90_000 })

type Sums = { received: string, tax: string, before_tax: string | null }
type Out = { year: number, years: number[], accounts: (Sums & { account_id: number, payers: (Sums & { name: string })[] })[] } & Sums

const euro = (amount: string | null) =>
  amount === null ? '–' : new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'EUR' }).format(Number(amount)).replace('-', '−')
const api = async (page: Page, year?: number): Promise<Out> =>
  (await page.request.get(`/api/capital-income${year ? `?year=${year}` : ''}`)).json()
const open = async (page: Page, url: string) => {
  await page.goto(url)
  await page.waitForLoadState('networkidle')
}
const accountId = async (page: Page, name: string, bank?: string) =>
  (await accountsOf(page, name)).find(a => !bank || a.bank_name === bank)!.id
const section = async (page: Page) =>
  page.getByTestId(`capital-account-${await accountId(page, label, 'Tagesgeld')}`)

// Sums are global (other connections may exist), so expectations come from the API.
async function expectYear(page: Page, year: number) {
  const data = await api(page, year)
  await expect(page.getByTestId('capital-received').getByText(euro(data.received), { exact: true })).toBeVisible()
  await expect(page.getByTestId('capital-tax').getByText(euro(data.tax), { exact: true })).toBeVisible()
  await expect(page.getByTestId('capital-beforeTax').getByText(euro(data.before_tax), { exact: true })).toBeVisible()
  const id = await accountId(page, label, 'Tagesgeld')
  const account = data.accounts.find(a => a.account_id === id)!
  const own = await section(page)
  await expect(own.getByRole('row', { name: /^Total/ })).toContainText(euro(account.received))
  for (const payer of account.payers) {
    const row = own.getByRole('row', { name: new RegExp(payer.name) })
    for (const amount of [payer.received, payer.tax, payer.before_tax]) await expect(row).toContainText(euro(amount))
  }
  return account
}

test.afterAll(async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL })
  for (const name of [label, csv]) {
    const id = await connectionId(page, name)
    if (id) await page.request.delete(`/api/connections/${id}`, { data: {} })
  }
  await page.close()
})

test('interest and dividends with their tax, reached from the depot page, per year', async ({ page }) => {
  await connectDemo(page, login, label)
  await startSync(page, label, '1234')
  await answerTan(page)
  await expect(dialog(page).getByText(/5 accounts/)).toBeVisible()

  // Only today's depot value is stored: no curve is made up.
  await open(page, '/depot')
  const depot = page.getByTestId(`depot-${await accountId(page, label, 'Demo Depot')}`)
  await expect(depot.getByTestId('depot-total')).toBeVisible()
  await expect(depot.getByTestId('depot-history')).toHaveCount(0)

  await page.getByRole('link', { name: 'Capital income' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Capital income' })).toBeVisible()
  const current = (await api(page)).year
  const now = await expectYear(page, current)

  // The demo's history reaches back twelve months, so into the year before.
  const previous = current - 1
  await page.getByRole('combobox', { name: 'Year' }).click()
  await page.getByRole('option', { name: String(previous) }).click()
  await expect(page).toHaveURL(`/capital-income?year=${previous}`)
  const before = await expectYear(page, previous)
  // Interest and dividends, both taxed.
  const payers = [...now.payers, ...before.payers]
  expect([...new Set(payers.map(p => p.name))].sort()).toEqual(['Demo Bank Zinsen', 'Demo Welt ETF'])
  for (const payer of payers) expect(Number(payer.tax), payer.name).toBeGreaterThan(0)
  await expect(page.getByText('no tax information')).toHaveCount(0)
  await expect(page.getByText('tax certificate')).toBeVisible()

  await page.reload()
  await page.waitForLoadState('networkidle')
  await expect(page.getByRole('combobox', { name: 'Year' })).toContainText(String(previous))
  await expectYear(page, previous)
})

test('imported interest has no tax information: no sum before tax, and a note', async ({ page }) => {
  await open(page, '/connections')
  await page.getByRole('button', { name: 'Import file', exact: true }).click()
  await dialog(page).getByLabel('File', { exact: true }).setInputFiles({
    name: 'export.csv',
    mimeType: 'text/csv',
    buffer: Buffer.from(`Date,Payee,Purpose,Amount\n${CSV_YEAR}-06-30,Example Bank,Zinsgutschrift,12.50\n`)
  })
  await dialog(page).getByLabel('Label').fill(csv)
  await dialog(page).getByRole('button', { name: 'Continue' }).click()
  await dialog(page).getByRole('button', { name: 'Import', exact: true }).click()
  await dialog(page).getByRole('button', { name: 'Done' }).click()

  await open(page, `/capital-income?year=${CSV_YEAR}`)
  const own = page.getByTestId(`capital-account-${await accountId(page, csv)}`)
  await expect(own.getByRole('row', { name: /Example Bank/ })).toContainText('€12.50')
  await expect(own.getByRole('row', { name: /Example Bank/ })).toContainText('–')
  await expect(own).toContainText('1 income transaction has no tax information.')
  await expect(page.getByTestId('capital-beforeTax').getByText('–', { exact: true })).toBeVisible()
})

test('an unusable year means the current one, a year without income says so', async ({ page }) => {
  await open(page, '/capital-income?year=abc')
  const { year } = await api(page)
  await expect(page.getByRole('combobox', { name: 'Year' })).toContainText(String(year))
  await open(page, '/capital-income?year=1980')
  await expect(page.getByText('There is no capital income for 1980.')).toBeVisible()
})

// The page renders on the server, so a mocked answer needs a client-side navigation.
test('payers without a name and sales without tax information are named', async ({ page }) => {
  const sums = { received: '0.00', tax: '0.00', before_tax: null, unknown_tax: 0, other_tax: '0.00', unknown_other_tax: 2 }
  await page.route('**/api/capital-income*', route => route.fulfill({
    json: {
      currency: 'EUR', other_currencies: ['USD'], years: [2026], year: 2026, ...sums,
      accounts: [{
        account_id: 1, name: 'Mock', ...sums,
        payers: [{ name: null, received: '1.00', tax: '0.00', before_tax: null, unknown_tax: 1, count: 1 }]
      }]
    }
  }))
  await open(page, '/depot')
  await page.getByRole('link', { name: 'Capital income' }).click()
  const own = page.getByTestId('capital-account-1')
  await expect(own.getByRole('row', { name: /No name/ })).toContainText('–')
  await expect(own).toContainText('2 sales have no tax information.')
  await expect(page.getByText('accounts in USD are not included')).toBeVisible()
})

test.describe('small screens', () => {
  test.use({ viewport: { width: 375, height: 740 } })
  test('no sideways scrolling', async ({ page }) => {
    const previous = (await api(page)).year - 1
    await open(page, `/capital-income?year=${previous}`)
    await expect((await section(page)).getByRole('table')).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
    await open(page, '/depot')
    await expect(page.getByRole('link', { name: 'Capital income' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
  })
})
