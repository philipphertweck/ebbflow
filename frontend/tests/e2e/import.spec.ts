import { expect, test, type Page } from '@playwright/test'
import { accountsOf, connectionId, dialog, openDelete, settled } from './demo'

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
  await page.getByRole('button', { name: 'Import file', exact: true }).click()
  await dialog(page).getByLabel('File', { exact: true }).setInputFiles(upload)
  await dialog(page).getByLabel('Label').fill(name)
  await dialog(page).getByRole('button', { name: 'Continue' }).click()
}

async function openAgain(page: Page, name: string, upload: ReturnType<typeof file>) {
  await page.goto('/connections')
  await page.waitForLoadState('networkidle')
  await row(page, name).getByRole('button', { name: `Import file: ${name}` }).click()
  await dialog(page).getByLabel('File', { exact: true }).setInputFiles(upload)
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
  await expect(preview).toContainText('−€1,234.56')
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

  await expect(row(page, label)).toContainText('Filled from statement files')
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
  // On the phone the last step's button takes the full width, as in the other dialogs.
  await page.setViewportSize({ width: 375, height: 740 })
  await settled(dialog(page))
  const form = (await dialog(page).locator('form:visible').boundingBox())!
  expect((await submit(page).boundingBox())!.width).toBeCloseTo(form.width, 0)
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
  expect(await connectionId(page, label)).toBeDefined()
  await page.goto('/connections')
  await page.waitForLoadState('networkidle')
  await openDelete(page, label)
  await dialog(page).getByRole('button', { name: 'Delete', exact: true }).click()
  await expect(row(page, label)).toHaveCount(0)
  expect(await connectionId(page, label)).toBeUndefined()
})

// camt, MT940 and OFX: invented data, published example IBAN
const IBAN = 'DE89370400440532013000'
const upload = (name: string, text: string) => ({ name, mimeType: 'application/octet-stream', buffer: Buffer.from(text) })

const entry = (day: string, amount: string, side: 'CRDT' | 'DBIT', party: string, status = 'BOOK') =>
  `<Ntry><Amt Ccy="EUR">${amount}</Amt><CdtDbtInd>${side}</CdtDbtInd><Sts>${status}</Sts>`
  + `<BookgDt><Dt>2026-06-${day}</Dt></BookgDt><NtryDtls><TxDtls><RltdPties><${side === 'DBIT' ? 'Cdtr' : 'Dbtr'}>`
  + `<Nm>${party}</Nm></${side === 'DBIT' ? 'Cdtr' : 'Dbtr'}></RltdPties></TxDtls></NtryDtls></Ntry>`
const camt = '<?xml version="1.0" encoding="UTF-8"?><Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.02">'
  + `<BkToCstmrStmt><Stmt><Acct><Id><IBAN>${IBAN}</IBAN></Id><Ccy>EUR</Ccy></Acct>`
  + '<Bal><Tp><CdOrPrtry><Cd>CLBD</Cd></CdOrPrtry></Tp><Amt Ccy="EUR">1500.00</Amt><CdtDbtInd>CRDT</CdtDbtInd>'
  + '<Dt><Dt>2026-06-30</Dt></Dt></Bal>'
  + entry('01', '12.34', 'DBIT', 'Demo Shop') + entry('02', '2000.00', 'CRDT', 'Demo Employer')
  + entry('03', '5.00', 'DBIT', 'Demo Kiosk', 'PDNG') + '</Stmt></BkToCstmrStmt></Document>'

const mt940 = [
  ':20:STARTUMS', `:25:${IBAN}`, ':28C:1/1', ':60F:C260601EUR0,00',
  ':61:2606010601D23,45NMSCNONREF', ':86:166?00Booking?20Order 1?32Demo Shop',
  ':61:2606020602C100,00NMSCNONREF', ':86:166?00Booking?20Refund?32Demo Club',
  ':62F:C260630EUR876,55', '-', ''
].join('\r\n')

const ofxTx = (id: string, amount: string, name: string) =>
  `<STMTTRN>\n<TRNTYPE>OTHER\n<DTPOSTED>20260605\n<TRNAMT>${amount}\n<FITID>${id}\n<NAME>${name}\n</STMTTRN>\n`
const ofx = 'OFXHEADER:100\nDATA:OFXSGML\nVERSION:102\n\n<OFX>\n<BANKMSGSRSV1>\n<STMTTRNRS>\n<STMTRS>\n<CURDEF>CHF\n'
  + `<BANKACCTFROM>\n<ACCTID>${IBAN}\n<ACCTTYPE>CHECKING\n</BANKACCTFROM>\n<BANKTRANLIST>\n`
  + ofxTx('A1', '-7.50', 'Demo Bakery') + ofxTx('A2', '300.00', 'Demo Friend')
  + '</BANKTRANLIST>\n<LEDGERBAL>\n<BALAMT>-42.10\n<DTASOF>20260630\n</LEDGERBAL>\n'
  + '</STMTRS>\n</STMTTRNRS>\n</BANKMSGSRSV1>\n</OFX>\n'

const statements = [
  { format: 'camt', file: upload('auszug.xml', camt), currency: 'EUR', balance: '1,500.00', shown: '€1,500.00', pending: '1 pending one skipped' },
  { format: 'MT940', file: upload('auszug.sta', mt940), currency: 'EUR', balance: '876.55', shown: '€876.55', pending: 'no pending ones skipped' },
  { format: 'OFX', file: upload('export.qfx', ofx), currency: 'CHF', balance: '-42.10', shown: '−CHF', pending: 'no pending ones skipped' }
]

test.describe('statement files', () => {
  // also after a failure, so that the database stays as it was
  test.afterAll(async ({ browser }) => {
    const page = await browser.newPage()
    for (const { format } of statements) {
      const id = await connectionId(page, `${format} ${run}`)
      if (id) await page.request.delete(`/api/connections/${id}`, { data: {} })
    }
    await page.close()
  })

  for (const s of statements) {
    test(`${s.format}: no column step, balance from the file, re-import gives duplicates`, async ({ page }) => {
      const name = `${s.format} ${run}`
      await openNew(page, name, s.file)
      await expect(dialog(page).getByTestId('import-format')).toHaveText(`Detected format: ${s.format}`)
      await expect(dialog(page).getByTestId('import-counts')).toHaveText(`2 entries, ${s.pending}`)
      await expect(dialog(page).getByRole('textbox', { name: 'Currency' })).toHaveValue(s.currency)
      await expect(dialog(page).getByRole('textbox', { name: 'Currency' })).toBeDisabled()
      await expect(dialog(page).getByLabel('Booking date')).toHaveCount(0)
      const balance = dialog(page).getByLabel('Balance', { exact: true })
      await expect(balance).toHaveValue(s.balance)
      await expect(dialog(page).getByLabel('Balance date')).toHaveValue('2026-06-30')
      await balance.fill('')
      await expect(dialog(page).getByText('The file states a balance')).toBeVisible()
      await expect(submit(page)).toBeDisabled()
      await balance.fill(s.balance)
      await submit(page).click()
      await expect(result(page)).toContainText('2 new transactions')
      await dialog(page).getByRole('button', { name: 'Done' }).click()

      await openAgain(page, name, s.file)
      await submit(page).click()
      await expect(result(page)).toContainText('No new transactions')
      await expect(result(page)).toContainText('2 existing transactions skipped')

      const [account] = await accountsOf(page, name)
      await page.goto('/accounts')
      await expect(page.getByTestId(`account-${account!.id}`)).toContainText(s.shown)
      await expect(page.getByTestId(`account-${account!.id}`)).toContainText(s.balance.replace('-', ''))
    })
  }

  test('a corrected balance wins; another format and a broken file show why', async ({ page }) => {
    const name = `camt ${run}`
    await openAgain(page, name, statements[0]!.file)
    await dialog(page).getByLabel('Balance', { exact: true }).fill('1,234.56')
    await submit(page).click()
    await dialog(page).getByRole('button', { name: 'Done' }).click()
    const [account] = await accountsOf(page, name)
    await page.goto('/accounts')
    await expect(page.getByTestId(`account-${account!.id}`)).toContainText('€1,234.56')

    await openAgain(page, name, statements[1]!.file)
    await expect(dialog(page).getByText('This account imports camt files, this file is MT940')).toBeVisible()

    await openAgain(page, name, upload('kaputt.xml', camt.slice(0, 300)))
    await expect(dialog(page).getByText('The file cannot be read as camt')).toBeVisible()
  })
})
