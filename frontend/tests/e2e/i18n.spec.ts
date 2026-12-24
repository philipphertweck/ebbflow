import { expect, test } from '@playwright/test'

const nav = (page: import('@playwright/test').Page, text: string) =>
  page.getByRole('link', { name: text, exact: true })

for (const [locale, text] of [['en-US', 'Connections'], ['de-DE', 'Verbindungen'], ['de-AT', 'Verbindungen'], ['fr-FR', 'Verbindungen']] as const) {
  test.describe(`browser ${locale}`, () => {
    test.use({ locale })
    test(`shows ${text}`, async ({ page }) => {
      await page.goto('/')
      await expect(nav(page, text)).toBeVisible()
    })
  })
}

test.describe('no flash after hydration', () => {
  test.use({ locale: 'en-US' })
  test('stays English, no hydration warning', async ({ page }) => {
    const logs: string[] = []
    page.on('console', m => logs.push(m.text()))
    const res = await page.goto('/')
    // The first HTML response itself must already be English
    const html = await res!.text()
    expect(html).toContain('Connections')
    expect(html).not.toContain('Verbindungen')
    await expect(nav(page, 'Connections')).toBeVisible()
    await page.waitForLoadState('networkidle')
    await expect(nav(page, 'Connections')).toBeVisible()
    expect(logs.filter(l => l.includes('Hydration'))).toEqual([])
  })
})

test.describe('switcher and cookie', () => {
  test.use({ locale: 'en-US' })
  test('switching to German sticks across reload', async ({ page, context }) => {
    await page.goto('/')
    await page.getByTestId('lang-switch').click()
    await page.getByTestId('lang-de').click()
    // setLocale is async: wait for the switch before reloading
    await expect(nav(page, 'Verbindungen')).toBeVisible()
    await page.reload()
    await expect(nav(page, 'Verbindungen')).toBeVisible()
    const cookie = (await context.cookies()).find(c => c.name === 'ebbflow_lang')
    expect(cookie?.value).toBe('de')
  })
  test.describe('unsupported cookie value', () => {
    // An unknown cookie is ignored and detection continues: with a browser that asks for
    // neither language this ends at the German fallback (an en-US browser would get English).
    test.use({ locale: 'fr-FR' })
    test('falls back to German', async ({ page, context, baseURL }) => {
      await context.addCookies([{ name: 'ebbflow_lang', value: 'fr', url: baseURL! }])
      await page.goto('/')
      await expect(nav(page, 'Verbindungen')).toBeVisible()
    })
  })
})

for (const [locale, accounts, transactions, all] of [
  ['de-DE', 'Konten', 'Buchungen', 'Alle Konten'],
  ['en-US', 'Accounts', 'Transactions', 'All accounts']
] as const) {
  test.describe(`pages in ${locale}`, () => {
    test.use({ locale })
    test('accounts heading', async ({ page }) => {
      await page.goto('/accounts')
      await expect(page.getByRole('heading', { name: accounts, exact: true })).toBeVisible()
    })
    test('transactions heading and account select', async ({ page }) => {
      await page.goto('/transactions')
      await expect(page.getByRole('heading', { name: transactions, exact: true })).toBeVisible()
      await expect(page.getByRole('combobox').first()).toContainText(all)
    })
  })
}

test.describe('login page', () => {
  test.use({ locale: 'en-US', storageState: { cookies: [], origins: [] } })
  test('has the language switch, without the profile menu', async ({ page }) => {
    await page.goto('/login')
    await page.waitForLoadState('networkidle')
    await expect(page.getByRole('button', { name: 'Profile' })).toHaveCount(0)
    await page.getByTestId('lang-switch').click()
    await page.getByTestId('lang-de').click()
    await expect(page.getByRole('heading', { name: 'Anmelden' })).toBeVisible()
  })
})

test.describe('switcher accessible name', () => {
  test.use({ locale: 'de-DE' })
  test('says Sprache and keeps the visible code', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByTestId('lang-switch')).toHaveAccessibleName(/Sprache.*DE/)
  })
})

for (const locale of ['en-US', 'de-DE'] as const) {
  test.describe(`no hydration warning on other pages (${locale})`, () => {
    test.use({ locale })
    for (const path of ['/', '/budgets', '/forecast', '/contracts', '/depot', '/status', '/accounts', '/transactions', '/categories']) {
      test(path, async ({ page }) => {
        const logs: string[] = []
        page.on('console', m => logs.push(m.text()))
        await page.goto(path)
        await page.waitForLoadState('networkidle')
        expect(logs.filter(l => l.includes('Hydration'))).toEqual([])
      })
    }
  })
}
