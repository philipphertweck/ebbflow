import { expect, test, type Page } from '@playwright/test'

// The demo data has no overdue and no non-monthly contract, so the list is mocked.
const contract = (patch: object) => ({
  account_id: 1, amount: '-12.00', category_id: null, count: 3, counterparty_key: 'x', currency: 'EUR', direction: 'out',
  dismissed: false, interval: 'monthly', last_date: '2020-01-05', monthly_amount: '-12.00', name: 'x', next_date: '2099-02-05', ...patch
})

// The page renders on the server, so a mocked answer needs a client-side navigation.
async function visit(page: Page, items?: object[]) {
  const categories: { id: number, key: string | null }[] = await (await page.request.get('/api/categories')).json()
  const id = (key: string) => categories.find(c => c.key === key)!.id
  await page.route('**/api/accounts', route => route.fulfill({ json: [{ id: 1, name: 'Girokonto' }] }))
  await page.route('**/api/recurring', route => route.fulfill({ json: { items: items ?? [
    contract({ name: 'Late Power', category_id: id('utilities'), next_date: '2020-02-05' }),
    contract({ name: 'Yearly Cover', category_id: id('insurance'), interval: 'yearly', amount: '-240.00', monthly_amount: '-20.00' })
  ] } }))
  await page.goto('/connections')
  await page.waitForLoadState('networkidle')
  await page.getByRole('link', { name: 'Contracts', exact: true }).click()
  await expect(page.getByTestId('contract-row')).toHaveCount(2)
}

for (const [size, viewport] of [['desktop', { width: 1440, height: 900 }], ['phone', { width: 375, height: 740 }]] as const) {
  test(`${size}: an overdue and a yearly contract say so`, async ({ page }, info) => {
    await page.setViewportSize(viewport)
    await visit(page)
    const [late, yearly] = [page.getByTestId('contract-row').nth(0), page.getByTestId('contract-row').nth(1)]
    await expect(late.getByText('due since 05/02/2020').filter({ visible: true })).toBeVisible()
    // The title says expense, so the sum carries no sign.
    await expect(page.getByTestId('total-expenses')).toContainText(/month\s*€32\.00/)
    await expect(yearly).toContainText('−€240.00')
    await expect(yearly.getByText(size === 'phone' ? /−€20\.00 per month/ : '−€20.00').filter({ visible: true })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width)
    await page.screenshot({ path: info.outputPath(`contracts-${size}.png`), fullPage: true })
  })
}

for (const width of [1024, 1280, 1440]) {
  test(`${width}px: the name column takes the free width, a large amount fits`, async ({ page }, info) => {
    await page.setViewportSize({ width, height: 900 })
    const large = { count: 12, amount: '-12345.67', monthly_amount: '-12345.67' }
    await visit(page, [contract({ name: 'Rent', ...large }), contract({ name: 'Late Power', next_date: '2020-02-05', ...large })])
    const row = page.getByTestId('contract-row').first()
    const meta = row.getByText('Girokonto · monthly · 12 bookings')
    expect((await meta.boundingBox())!.height).toBeLessThan(25)
    for (const cell of await row.locator('td').all())
      expect(await cell.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(0)
    await page.screenshot({ path: info.outputPath(`contracts-${width}.png`), fullPage: true })
  })
}

test('category icons come from the bundle, not from an icon server', async ({ page }) => {
  const asked: string[] = []
  await page.route(/\/api\/_nuxt_icon\/|iconify|simplesvg|unisvg/, (route) => {
    asked.push(decodeURIComponent(route.request().url()))
    return route.abort()
  })
  await visit(page)
  for (const [row, icon] of [[0, 'plug-zap'], [1, 'shield']] as const) {
    const mark = page.getByTestId('contract-row').nth(row).getByTestId('category-icon').locator('span')
    await expect(mark).toHaveClass(new RegExp(`lucide:${icon}`))
    await expect(mark).toHaveCSS('mask-image', /svg/)
  }
  expect(asked).toEqual([])
})
