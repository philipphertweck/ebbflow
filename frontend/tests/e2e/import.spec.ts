import { expect, test, type Page } from '@playwright/test'
import { accountsOf, connectionId, dialog } from './demo'

// Writes CSV accounts into the running stack's database; labels are unique per run and every
// assertion is scoped to this run's accounts. All data is invented (IBANs with check digits 00).
const run = Date.now()
const label = `CSV ${run}`
const other = `CSV other ${run}`

test.describe.configure({ mode: 'serial', timeout: 90_000 })

const HEAD = 'Buchungstag;Wertstellung;Begünstigter/Zahlungspflichtiger;Buchungstext;Verwendungszweck;IBAN;Betrag (EUR)'
const BAKERY = '02.11.2026;02.11.2026;REWE Markt Göttingen;Kartenzahlung;Brötchen für Jürgen;DE00123456780000000001;-1.234,56'
const SALARY = '04.11.2026;04.11.2026;Beispiel GmbH;Überweisung;Gehalt November;DE00123456780000000002;3.000,00'
const EXTRA = '05.11.2026;05.11.2026;Café Müller;Kartenzahlung;Kaffee;;-3,50'

// Windows-1252 (equal to latin1 for umlauts), with the usual lines of account information first
const germanFile = (...rows: string[]) => ({
  name: 'umsaetze.csv',
  mimeType: 'text/csv',
  buffer: Buffer.from(
    ['Kontonummer:;DE00 0000 0000 0000 0000 00;', '', 'Zeitraum:;01.11.2026 - 30.11.2026;', '', HEAD, ...rows, ''].join('\r\n'),
    'latin1'
  )
})
const file = (text: string) => ({ name: 'export.csv', mimeType: 'text/csv', buffer: Buffer.from(text) })

const row = (page: Page, name: string) => page.locator('li', { hasText: name })
const submit = (page: Page) => dialog(page).getByRole('button', { name: 'Import', exact: true })
const result = (page: Page) => dialog(page).getByTestId('import-result')

async function openNew(page: Page, name: string, upload: ReturnType<typeof file>) {
  await page.goto('/connections')
  await page.waitForLoadState('networkidle')
  await page.getByRole('button', { name: 'Import CSV' }).click()
  await dialog(page).getByLabel('CSV file').setInputFiles(upload)
  await dialog(page).getByLabel('Label').fill(name)
  await dialog(page).getByRole('button', { name: 'Continue' }).click()
}

async function openAgain(page: Page, name: string, upload: ReturnType<typeof file>) {
  await page.goto('/connections')
  await page.waitForLoadState('networkidle')
  await row(page, name).getByRole('button', { name: 'Import file' }).click()
  await dialog(page).getByLabel('CSV file').setInputFiles(upload)
  await dialog(page).getByRole('button', { name: 'Continue' }).click()
}

async function transactions(page: Page, name: string) {
  const [account] = await accountsOf(page, name)
  const response = await page.request.get(`/api/transactions?account_id=${account!.id}&limit=50`)
  return (await response.json()).items as { purpose: string, category_id: number | null }[]
}

test('import a German file: preview, new account, categories', async ({ page }) => {
  await openNew(page, label, germanFile(BAKERY, SALARY))
  const preview = dialog(page).getByTestId('import-preview')
  await expect(preview).toContainText('REWE Markt Göttingen')
  await expect(preview).toContainText('Brötchen für Jürgen')
  await expect(preview).toContainText('02/11/2026')
  await expect(preview).toContainText('-€1,234.56')
  await expect(dialog(page).getByTestId('import-counts')).toHaveText('2 rows, none skipped')

  // A second purpose column: remembered for the next file of this account.
  await dialog(page).getByLabel('Purpose').click()
  await page.getByRole('option', { name: 'Buchungstext' }).click()
  await page.keyboard.press('Escape')
  await expect(preview).toContainText('Brötchen für Jürgen Kartenzahlung')

  await submit(page).click()
  await expect(result(page)).toContainText('2 new transactions')
  await expect(result(page)).toContainText('No duplicates')
  await dialog(page).getByRole('button', { name: 'Done' }).click()

  await expect(row(page, label)).toContainText('Filled from CSV files')
  await expect(row(page, label)).toContainText('Without a balance')
  await expect(row(page, label).getByRole('button', { name: 'Sync' })).toHaveCount(0)

  const categories: { id: number, key: string | null }[] = await (await page.request.get('/api/categories')).json()
  const keys = (await transactions(page, label)).map(tx => categories.find(c => c.id === tx.category_id)?.key)
  expect(keys.sort()).toEqual(['groceries', 'salary'])
})

test('an overlapping file: duplicates are reported and the mapping is remembered', async ({ page }) => {
  await openAgain(page, label, germanFile(BAKERY, SALARY, EXTRA))
  await expect(dialog(page).getByLabel('Purpose')).toContainText('Buchungstext')
  await submit(page).click()
  await expect(result(page)).toContainText('1 new transaction')
  await expect(result(page)).toContainText('2 existing transactions skipped')
  expect(await transactions(page, label)).toHaveLength(3)
})

test('a broken row blocks the import and names the line', async ({ page }) => {
  await openAgain(page, label, germanFile(BAKERY, '06.11.2026;06.11.2026;Test;Lastschrift;kaputt;;zwölf'))
  // line 7: four lines of account information, the header and one good row before it
  await expect(dialog(page).getByText('Line 7, column “Betrag (EUR)”: Unreadable amount')).toBeVisible()
  await expect(submit(page)).toBeDisabled()
})

test('ambiguous amounts ask for the decimal mark', async ({ page }) => {
  await openNew(page, other, file('Date,Payee,Amount\n2026-10-01,Example Shop,"1,234"\n'))
  await expect(dialog(page).getByText('can be read two ways')).toBeVisible()
  await expect(submit(page)).toBeDisabled()
  await dialog(page).getByLabel('Decimal mark').click()
  await page.getByRole('option', { name: 'Point (1,234.56)' }).click()
  await expect(dialog(page).getByTestId('import-preview')).toContainText('€1,234.00')
  await expect(submit(page)).toBeEnabled()
})

test('a balance, typed the German way, shows on the account', async ({ page }) => {
  await openAgain(page, label, germanFile(EXTRA))
  await dialog(page).getByLabel('Balance (optional)').fill('1,2,3')
  await expect(submit(page)).toBeDisabled()
  await dialog(page).getByLabel('Balance (optional)').fill('1.765,44')
  await submit(page).click()
  await expect(result(page)).toContainText('No new transactions')
  await dialog(page).getByRole('button', { name: 'Done' }).click()
  await expect(row(page, label)).not.toContainText('Without a balance')

  const [account] = await accountsOf(page, label)
  await page.goto('/accounts')
  await expect(page.getByTestId(`account-${account!.id}`)).toContainText('€1,765.44')
})

test('delete removes the CSV accounts', async ({ page }) => {
  // The second one only exists if something was imported into it, so make sure it did not.
  expect(await connectionId(page, other)).toBeUndefined()
  const id = await connectionId(page, label)
  await page.goto('/connections')
  await page.waitForLoadState('networkidle')
  await page.getByTestId(`delete-${id}`).click()
  await dialog(page).getByRole('button', { name: 'Delete', exact: true }).click()
  await expect(row(page, label)).toHaveCount(0)
  expect(await connectionId(page, label)).toBeUndefined()
})
