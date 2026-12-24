import { expect, test, type Page } from '@playwright/test'

const PAGES = [
  ['/', 'Overview'], ['/budgets', 'Budgets'], ['/forecast', 'Forecast'], ['/contracts', 'Contracts'],
  ['/depot', 'Portfolio'], ['/capital-income', 'Capital income'], ['/transactions', 'Transactions'],
  ['/categories', 'Categories'], ['/accounts', 'Accounts'], ['/connections', 'Connections'],
  ['/status', 'Status'], ['/login', 'Log in']
] as const

const open = async (page: Page, path: string) => {
  await page.goto(path)
  await page.waitForLoadState('networkidle')
}
const nav = (page: Page) => page.getByRole('navigation', { name: 'Main navigation' })
const entries = (page: Page) => nav(page).getByRole('link')

test('desktop: a sidebar with every page, the current one marked', async ({ page }) => {
  await open(page, '/transactions')
  await expect(nav(page)).toHaveCount(1)
  await expect(entries(page)).toHaveText(['Overview', 'Transactions', 'Accounts', 'Portfolio',
    'Budgets & goals', 'Contracts', 'Forecast', 'Categories', 'Connections'])
  await expect(page.getByTestId('nav-more')).toBeHidden()
  await expect(nav(page).locator('[aria-current]')).toHaveText('Transactions')
  // A sub-page marks its parent.
  await open(page, '/capital-income')
  await expect(nav(page).locator('[aria-current]')).toHaveText('Portfolio')
})

test('the skip link leads to the content', async ({ page }) => {
  await open(page, '/accounts')
  await page.keyboard.press('Tab')
  const skip = page.getByRole('link', { name: 'Skip to content' })
  await expect(skip).toBeFocused()
  await expect(skip).toBeInViewport()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('main')).toBeFocused()
  await expect(page).toHaveURL('/accounts')
})

test('every page has its title and one heading', async ({ page }) => {
  for (const [path, title] of PAGES.filter(([path]) => path !== '/login')) {
    await open(page, path)
    await expect(page).toHaveTitle(`${title} · Ebbflow`)
    await expect(page.getByRole('heading', { level: 1 }), path).toHaveCount(1)
  }
})

test('the appearance switch survives a reload', async ({ page }) => {
  const logs: string[] = []
  page.on('console', m => logs.push(m.text()))
  await open(page, '/')
  const choose = async (name: string) => {
    await page.getByRole('button', { name: 'Profile' }).click()
    await page.getByRole('menuitemcheckbox', { name }).click()
  }
  const themeColors = () => page.locator('meta[name="theme-color"]').evaluateAll(
    metas => metas.map(m => (m as HTMLMetaElement).content))
  expect(await themeColors()).toEqual(['#ffffff', '#0f171c'])
  await choose('Dark')
  await expect(page.locator('html')).toHaveClass(/dark/)
  await expect.poll(themeColors).toEqual(['#0f171c', '#0f171c'])
  await page.reload()
  await page.waitForLoadState('networkidle')
  await expect(page.locator('html')).toHaveClass(/dark/)
  await page.getByRole('button', { name: 'Profile' }).click()
  await expect(page.getByRole('menuitemcheckbox', { name: 'Dark' })).toBeChecked()
  await page.keyboard.press('Escape')
  await choose('Light')
  await expect(page.locator('html')).not.toHaveClass(/dark/)
  // Also after a change of page, which rewrites the head.
  await choose('Dark')
  await nav(page).getByRole('link', { name: 'Accounts', exact: true }).click()
  await expect(page).toHaveTitle('Accounts · Ebbflow')
  expect(await themeColors()).toEqual(['#0f171c', '#0f171c'])
  await choose('Light')
  expect(logs.filter(l => l.includes('Hydration'))).toEqual([])
})

test.describe('phone', () => {
  test.use({ viewport: { width: 375, height: 740 } })

  test('a bottom bar, the rest behind "More"', async ({ page }) => {
    await open(page, '/')
    await expect(nav(page)).toHaveCount(1)
    await expect(entries(page)).toHaveText(['Overview', 'Transactions', 'Budgets', 'Contracts'])
    await expect(nav(page).locator('[aria-current]')).toHaveText('Overview')

    await page.getByTestId('nav-more').click()
    const sheet = page.getByRole('dialog')
    await expect(sheet.getByRole('link')).toHaveText(['Accounts', 'Portfolio', 'Forecast', 'Categories', 'Connections'])
    await expect(sheet.getByRole('button', { name: /Language.*EN/ })).toBeVisible()
    await sheet.getByRole('button', { name: 'Profile' }).click()
    await expect(page.getByRole('menuitem', { name: 'Status' })).toBeVisible()
    await expect(page.getByRole('menuitem', { name: 'Change password' })).toBeVisible()
    await expect(page.getByRole('menuitem', { name: 'Log out' })).toBeVisible()
    await page.keyboard.press('Escape')

    await sheet.getByRole('link', { name: 'Accounts' }).click()
    await expect(page).toHaveURL('/accounts')
    await expect(sheet).toHaveCount(0)
    await expect(page.getByTestId('nav-more')).toHaveAttribute('aria-current', 'true')
  })

  test('the bar is at least 44px high and no page scrolls sideways', async ({ page }) => {
    for (const [path] of PAGES.filter(([path]) => path !== '/login')) {
      await open(page, path)
      expect(await page.evaluate(() => document.documentElement.scrollWidth), path).toBeLessThanOrEqual(375)
    }
    for (const item of await entries(page).all()) {
      expect((await item.boundingBox())!.height).toBeGreaterThanOrEqual(44)
    }
  })

  test.describe('without a session', () => {
    test.use({ storageState: { cookies: [], origins: [] } })
    test('the login page has no navigation', async ({ page }) => {
      await open(page, '/login')
      await expect(page).toHaveTitle('Log in · Ebbflow')
      await expect(page.getByRole('navigation')).toHaveCount(0)
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
    })
  })
})
