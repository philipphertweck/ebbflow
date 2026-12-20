import { expect, test, type Page } from '@playwright/test'

// Writes demo data into the running stack's database: the login is unique per run and every
// assertion is scoped to this run's connection, never to global counts.
const login = `demo-${Date.now()}`.replace(/0/g, 'x') // no "0000" inside, the wrong-PIN test greps for it
const label = `Demo ${login}`

test.describe.configure({ mode: 'serial', timeout: 90_000 })

type Account = { id: number, bank_name: string, name: string, kind: string, kind_set_by_user: boolean, connection_id: number }

async function myAccounts(page: Page): Promise<Account[]> {
  const connections: { id: number, label: string }[] = await (await page.request.get('/api/connections')).json()
  const id = connections.find(c => c.label === label)?.id
  const accounts: Account[] = await (await page.request.get('/api/accounts')).json()
  return accounts.filter(a => a.connection_id === id)
}

async function myTransactionTotal(page: Page): Promise<number> {
  let total = 0
  for (const a of await myAccounts(page)) {
    const r = await page.request.get(`/api/transactions?account_id=${a.id}&limit=1`)
    total += (await r.json()).total
  }
  return total
}

const dialog = (page: Page) => page.getByRole('dialog')

async function startSync(page: Page, pin: string) {
  await page.goto('/connections')
  await page.locator('li', { hasText: label }).getByRole('button', { name: 'Sync' }).click()
  await dialog(page).getByLabel('PIN').fill(pin)
  await dialog(page).getByRole('button', { name: 'Start sync' }).click()
}

async function answerTan(page: Page) {
  await dialog(page).getByRole('textbox').fill('123456')
  await dialog(page).getByRole('button', { name: 'Send' }).click()
}

test('connect the demo bank and sync, with a reload during the approval', async ({ page }) => {
  await page.goto('/connections')
  await page.getByRole('button', { name: 'Connect a bank' }).click()
  await dialog(page).getByRole('combobox').click()
  await page.getByRole('option', { name: 'Demo bank' }).click()
  await dialog(page).getByLabel('Label').fill(label)
  await dialog(page).getByLabel('Login').fill(login)
  await dialog(page).getByRole('button', { name: 'Connect', exact: true }).click()
  await expect(page.locator('li', { hasText: label })).toBeVisible()

  await startSync(page, '1234')
  await expect(dialog(page).getByText('Please approve in the demo app')).toBeVisible()

  // The dialog resumes the live run by itself after a reload.
  await page.reload()
  await expect(dialog(page)).toContainText(`Sync ${label}`)
  await expect(dialog(page).getByText(/Enter the TAN/)).toBeVisible()
  await answerTan(page)
  await expect(dialog(page).getByText(/4 accounts/)).toBeVisible()
})

test('accounts: four of them, Festgeld is balance only; rename and set the kind', async ({ page }) => {
  const accounts = await myAccounts(page)
  expect(accounts.map(a => a.bank_name).sort()).toEqual(
    ['Festgeld 12 Monate', 'Girokonto', 'Tagesgeld', 'Visa Kreditkarte']
  )
  const byName = (n: string) => accounts.find(a => a.bank_name === n)!
  await page.goto('/accounts')
  const row = (n: string) => page.getByTestId(`account-${byName(n).id}`)
  await expect(row('Festgeld 12 Monate')).toContainText('balance only')

  await row('Girokonto').getByRole('button', { name: 'Edit' }).click()
  await dialog(page).getByLabel('Name').fill('Shared account')
  await dialog(page).getByRole('button', { name: 'Save' }).click()
  await expect(row('Girokonto')).toContainText('Shared account')

  await row('Tagesgeld').getByRole('button', { name: 'Edit' }).click()
  await dialog(page).getByRole('combobox').click()
  await page.getByRole('option', { name: 'Savings account' }).click()
  await dialog(page).getByRole('button', { name: 'Save' }).click()
  await expect(row('Tagesgeld')).toContainText('Savings account')
})

test('a second sync keeps names, kinds and the transaction count', async ({ page }) => {
  const before = await myTransactionTotal(page)
  expect(before).toBeGreaterThan(0)

  await startSync(page, '1234')
  await expect(dialog(page).getByText('Please approve in the demo app')).toBeVisible()
  await answerTan(page)
  await expect(dialog(page).getByText(/4 accounts/)).toBeVisible()

  const accounts = await myAccounts(page)
  expect(accounts).toHaveLength(4)
  const byBank = (n: string) => accounts.find(a => a.bank_name === n)!
  expect(byBank('Girokonto').name).toBe('Shared account')
  expect(byBank('Tagesgeld')).toMatchObject({ kind: 'savings', kind_set_by_user: true })
  expect(await myTransactionTotal(page)).toBe(before)
})

test('wrong PIN: error shown, the PIN is nowhere on the page', async ({ page }) => {
  await startSync(page, '0000')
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

async function myConnectionId(page: Page): Promise<number | undefined> {
  const connections: { id: number, label: string }[] = await (await page.request.get('/api/connections')).json()
  return connections.find(c => c.label === label)?.id
}

test('delete: cancel keeps the connection', async ({ page }) => {
  const id = await myConnectionId(page)
  expect(id).toBeDefined()
  await page.goto('/connections')
  await expect(page.getByTestId(`delete-${id}`)).toHaveAccessibleName(`Delete: ${label}`)
  await page.getByTestId(`delete-${id}`).click()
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
  await page.getByTestId(`delete-${id}`).click()
  await dialog(page).getByRole('button', { name: 'Delete', exact: true }).click()
  await expect(page.locator('li', { hasText: label })).toHaveCount(0)

  expect(await myConnectionId(page)).toBeUndefined()
  const remaining: { id: number }[] = await (await page.request.get('/api/accounts')).json()
  expect(remaining.filter(a => accountIds.includes(a.id))).toEqual([])
  await page.goto('/accounts')
  for (const a of accountIds) await expect(page.getByTestId(`account-${a}`)).toHaveCount(0)
})
