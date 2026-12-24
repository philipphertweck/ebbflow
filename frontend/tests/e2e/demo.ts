import { expect, type Locator, type Page } from '@playwright/test'

// Shared steps for specs that work with their own demo connection in the running stack.
export type Account = { id: number, bank_name: string, name: string, kind: string, kind_set_by_user: boolean, connection_id: number }

export const dialog = (page: Page) => page.getByRole('dialog')

// A dialog that is still opening is scaled, so sizes read from it are off. Await this before measuring.
export const settled = (el: Locator) =>
  el.evaluate(async (node) => { await Promise.all(node.getAnimations({ subtree: true }).map(a => a.finished)) })

export async function connectDemo(page: Page, login: string, label: string) {
  await page.goto('/connections')
  await page.getByRole('button', { name: 'Connect a bank' }).click()
  await dialog(page).getByRole('combobox').click()
  await page.getByRole('option', { name: 'Demo bank' }).click()
  await dialog(page).getByLabel('Label').fill(label)
  await dialog(page).getByLabel('Login').fill(login)
  await dialog(page).getByRole('button', { name: 'Connect', exact: true }).click()
  await expect(page.locator('li', { hasText: label })).toBeVisible()
}

export async function startSync(page: Page, label: string, pin: string) {
  await page.goto('/connections')
  await page.locator('li', { hasText: label }).getByRole('button', { name: 'Sync' }).click()
  await dialog(page).getByLabel('PIN').fill(pin)
  await dialog(page).getByRole('button', { name: 'Start sync' }).click()
}

export async function answerTan(page: Page) {
  // Wait for the question: before it, the PIN input would pass for the TAN textbox.
  await expect(dialog(page).getByText(/Enter the TAN/)).toBeVisible()
  await dialog(page).getByRole('textbox').fill('123456')
  await dialog(page).getByRole('button', { name: 'Send' }).click()
}

// Delete sits in the "..." menu of the connection's panel.
export async function openDelete(page: Page, label: string) {
  await page.getByRole('button', { name: `Actions: ${label}` }).click()
  await page.getByRole('menuitem', { name: 'Delete' }).click()
  await expect(dialog(page)).toContainText(label)
}

export async function connectionId(page: Page, label: string): Promise<number | undefined> {
  const connections: { id: number, label: string }[] = await (await page.request.get('/api/connections')).json()
  return connections.find(c => c.label === label)?.id
}

export async function accountsOf(page: Page, label: string): Promise<Account[]> {
  const id = await connectionId(page, label)
  const accounts: Account[] = await (await page.request.get('/api/accounts')).json()
  return accounts.filter(a => a.connection_id === id)
}
