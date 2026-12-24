import { expect, test, type Page } from '@playwright/test'
import { accountsOf, answerTan, connectDemo, connectionId, dialog, openDelete, startSync } from './demo'

// Writes demo data into the running stack's database: the login is unique per run and every
// assertion is scoped to this run's connection, never to global counts.
const login = `demo-${Date.now()}`.replace(/0/g, 'x') // no "0000" inside, the wrong-PIN test greps for it
const label = `Demo ${login}`

test.describe.configure({ mode: 'serial', timeout: 90_000 })

const myAccounts = (page: Page) => accountsOf(page, label)
const myConnectionId = (page: Page) => connectionId(page, label)

async function myTransactionTotal(page: Page): Promise<number> {
  let total = 0
  for (const a of await myAccounts(page)) {
    const r = await page.request.get(`/api/transactions?account_id=${a.id}&limit=1`)
    total += (await r.json()).total
  }
  return total
}

test('connect the demo bank and sync, with a reload during the approval', async ({ page }) => {
  await connectDemo(page, login, label)

  await startSync(page, label, '1234')
  await expect(dialog(page).getByText('Please approve in the demo app')).toBeVisible()

  // The dialog resumes the live run by itself after a reload.
  await page.reload()
  await expect(dialog(page)).toContainText(`Sync ${label}`)
  await answerTan(page)
  await expect(dialog(page).getByText(/5 accounts/)).toBeVisible()
})

test('the result of a sync is worded in the language of the interface', async ({ page, context, baseURL }) => {
  await context.addCookies([{ name: 'ebbflow_lang', value: 'de', url: baseURL! }])
  await page.goto('/connections')
  await expect(page.locator('li', { hasText: label }))
    .toContainText(/5 Konten, \d+ neue Buchungen, 2 Konten nur mit Kontostand/)

  // On the phone the two header buttons share one row in equal columns.
  await page.setViewportSize({ width: 375, height: 800 })
  const a = (await page.getByRole('button', { name: 'Datei importieren', exact: true }).boundingBox())!
  const b = (await page.getByRole('button', { name: 'Bank hinzufügen' }).boundingBox())!
  expect(b.y).toBe(a.y)
  expect(Math.abs(a.width - b.width)).toBeLessThan(1)
  expect(a.width + b.width).toBeGreaterThan(300)
})

test('accounts: five of them, Festgeld is balance only; rename and set the kind', async ({ page }) => {
  const accounts = await myAccounts(page)
  expect(accounts.map(a => a.bank_name).sort()).toEqual(
    ['Demo Depot', 'Festgeld 12 Monate', 'Girokonto', 'Tagesgeld', 'Visa Kreditkarte']
  )
  const byName = (n: string) => accounts.find(a => a.bank_name === n)!
  await page.goto('/accounts')
  const row = (n: string) => page.getByTestId(`account-${byName(n).id}`)
  await expect(row('Festgeld 12 Monate')).toContainText('balance only')
  await expect(row('Demo Depot')).not.toContainText('balance only')
  await expect(row('Demo Depot').getByRole('link', { name: 'View positions' })).toHaveAttribute('href', '/depot')

  // Grouped by kind, with a sum per group of more than one account.
  const all: { kind: string }[] = await (await page.request.get('/api/accounts')).json()
  for (const [kind, region] of [['current', 'Current account'], ['fixed_term', 'Fixed-term deposit']] as const) {
    const sum = page.getByRole('region', { name: region }).getByTestId(`sum-${kind}`)
    if (all.filter(a => a.kind === kind).length > 1) await expect(sum).toContainText('€')
    else await expect(sum).toHaveCount(0)
  }
  // The total on top is the figure of the dashboard's net worth block.
  const total = await page.getByTestId('accounts-total').textContent()
  await expect(page.getByRole('heading', { name: 'Total balance' })).toBeVisible()
  const { points } = await (await page.request.get('/api/overview/balances?days=365')).json()
  expect(total!.replace(/[^0-9]/g, '')).toBe(points.at(-1).balance.replace(/[^0-9]/g, ''))
  await row('Girokonto').getByRole('button', { name: 'Edit' }).click()
  await dialog(page).getByLabel('Name').fill('Shared account')
  await dialog(page).getByRole('button', { name: 'Save' }).click()
  await expect(row('Girokonto')).toContainText('Shared account')

  await row('Tagesgeld').getByRole('button', { name: 'Edit' }).click()
  await dialog(page).getByRole('combobox').click()
  await page.getByRole('option', { name: 'Savings account' }).click()
  await dialog(page).getByRole('button', { name: 'Save' }).click()
  await expect(page.getByRole('region', { name: 'Savings account' }).getByTestId(`account-${byName('Tagesgeld').id}`)).toBeVisible()
})

test('a second sync keeps names, kinds and the transaction count', async ({ page }) => {
  const before = await myTransactionTotal(page)
  expect(before).toBeGreaterThan(0)

  await startSync(page, label, '1234')
  await expect(dialog(page).getByText('Please approve in the demo app')).toBeVisible()
  await answerTan(page)
  await expect(dialog(page).getByText(/5 accounts/)).toBeVisible()

  const accounts = await myAccounts(page)
  expect(accounts).toHaveLength(5)
  const byBank = (n: string) => accounts.find(a => a.bank_name === n)!
  expect(byBank('Girokonto').name).toBe('Shared account')
  expect(byBank('Tagesgeld')).toMatchObject({ kind: 'savings', kind_set_by_user: true })
  expect(await myTransactionTotal(page)).toBe(before)
})

test('wrong PIN: error shown, the PIN is nowhere on the page', async ({ page }) => {
  await startSync(page, label, '0000')
  await expect(dialog(page).getByText('Wrong PIN')).toBeVisible()
  const leaks = () => page.evaluate(() => {
    const values = [...document.querySelectorAll('input, textarea')].map(e => (e as HTMLInputElement).value)
    return [...values, document.body.innerText].filter(t => t.includes('0000')).length
  })
  expect(await leaks()).toBe(0)
  await page.keyboard.press('Escape')
  await expect(dialog(page)).toHaveCount(0)
  expect(await leaks()).toBe(0)
})

test('delete: cancel keeps the connection', async ({ page }) => {
  const id = await myConnectionId(page)
  expect(id).toBeDefined()
  await page.goto('/connections')
  await page.waitForLoadState('networkidle')
  await openDelete(page, label)
  await expect(dialog(page)).toContainText('Delete connection')
  await expect(dialog(page)).toContainText(`Delete the connection “${label}”?`)
  await dialog(page).getByRole('button', { name: 'Cancel' }).click()
  await expect(dialog(page)).toHaveCount(0)
  await expect(page.locator('li', { hasText: label })).toBeVisible()
  expect(await myConnectionId(page)).toBe(id)
})

test('delete the demo connection: it and its accounts are gone', async ({ page }) => {
  // Ids first: once the connection is gone, myAccounts() can no longer find it by label.
  const id = await myConnectionId(page)
  const accountIds = (await myAccounts(page)).map(a => a.id)
  expect(id).toBeDefined()
  expect(accountIds.length).toBeGreaterThan(0)

  await page.goto('/connections')
  await page.waitForLoadState('networkidle')
  await openDelete(page, label)
  await dialog(page).getByRole('button', { name: 'Delete', exact: true }).click()
  await expect(page.locator('li', { hasText: label })).toHaveCount(0)

  expect(await myConnectionId(page)).toBeUndefined()
  const remaining: { id: number }[] = await (await page.request.get('/api/accounts')).json()
  expect(remaining.filter(a => accountIds.includes(a.id))).toEqual([])
  await page.goto('/accounts')
  for (const a of accountIds) await expect(page.getByTestId(`account-${a}`)).toHaveCount(0)
})
