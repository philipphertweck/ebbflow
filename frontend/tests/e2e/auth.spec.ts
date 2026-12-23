import { expect, test, type Page } from '@playwright/test'
import { logIn, PASSWORD, STATE } from './login'

// Every test brings its own session, so that logging out here never ends the one other specs use.
test.use({ storageState: { cookies: [], origins: [] } })
test.describe.configure({ mode: 'serial' })

const passwordField = (page: Page) => page.getByLabel('Password', { exact: true })
const logInButton = (page: Page) => page.getByRole('button', { name: 'Log in' })
const profile = (page: Page) => page.getByRole('button', { name: 'Profile' })

// The router leaves "/" and "?" unescaped in the address: compare the value, not the spelling.
const atLogin = (page: Page, next: string) => expect.poll(() => {
  const url = new URL(page.url())
  return [url.pathname, url.searchParams.get('next')]
}).toEqual(['/login', next])

async function submitLogin(page: Page, password = PASSWORD) {
  // Enabled means hydrated: what is typed before that is wiped by hydration.
  await expect(logInButton(page)).toBeEnabled()
  await passwordField(page).fill(password)
  await logInButton(page).click()
}

test('a visitor is sent to the login and back, query included', async ({ page }) => {
  const logs: string[] = []
  page.on('console', m => logs.push(m.text()))
  await page.goto('/transactions?q=demo&from=2020-01-01')
  await atLogin(page, '/transactions?q=demo&from=2020-01-01')
  await expect(page.getByRole('heading', { name: 'Log in' })).toBeVisible()
  await expect(passwordField(page)).toBeFocused()
  await expect(passwordField(page)).toHaveAttribute('autocomplete', 'current-password')
  await expect(page.getByRole('link', { name: 'Accounts', exact: true })).toHaveCount(0)
  await expect(profile(page)).toHaveCount(0)

  await submitLogin(page)
  await expect(page).toHaveURL('/transactions?q=demo&from=2020-01-01')
  await page.getByRole('button', { name: /^Filter( \(\d+\))?$/ }).click()
  await expect(page.getByLabel('From', { exact: true })).toHaveValue('2020-01-01')
  await expect(page.getByRole('searchbox')).toHaveValue('demo')
  await expect(profile(page)).toBeVisible()
  await page.waitForLoadState('networkidle')
  expect(logs.filter(l => l.includes('Hydration'))).toEqual([])
})

test('the server redirects before anything protected is rendered', async ({ request }) => {
  const redirect = await request.get('/accounts', { maxRedirects: 0 })
  expect(redirect.status()).toBe(302)
  expect(redirect.headers().location).toBe('/login?next=/accounts')
  await logIn(request)
  const page = await request.get('/accounts')
  expect(page.url()).toContain('/accounts')
  expect(page.headers()['cache-control']).toBe('no-store')
  expect(await page.text()).toContain('Profil') // no Accept-Language: German
})

test('a wrong password says so and clears the field', async ({ page }) => {
  await page.goto('/login')
  await submitLogin(page, 'not-the-password')
  await expect(page.getByRole('alert')).toContainText('Wrong password.')
  await expect(page).toHaveURL('/login')
  await expect(passwordField(page)).toHaveValue('')
  await expect(passwordField(page)).toBeFocused()
  // A right one resets the backend's count of wrong guesses.
  await submitLogin(page)
  await expect(page).toHaveURL('/')
})

test('a lock shows the time left; a changed state reloads the form', async ({ page }) => {
  // Mocked: really locking the installation would stop the other specs.
  await page.route('**/api/auth/login', route => route.fulfill({
    status: 429, headers: { 'Retry-After': '90' }, json: { detail: 'Too many wrong passwords' }
  }))
  await page.goto('/login')
  await page.waitForLoadState('networkidle')
  await submitLogin(page)
  await expect(page.getByRole('alert')).toContainText('Please wait 2 minutes.')

  await page.unroute('**/api/auth/login')
  await page.route('**/api/auth/login', route => route.fulfill({ status: 409, json: { detail: 'No password is set yet' } }))
  await page.route('**/api/auth/status', route => route.fulfill({ json: { password_set: false, logged_in: false } }))
  await submitLogin(page)
  await expect(page.getByRole('heading', { name: 'Set a password' })).toBeVisible()
  await expect(page.getByRole('alert')).toContainText('Something changed')
})

test('first visit: set the password, twice the same and long enough', async ({ page }) => {
  // Mocked: the database under test already has a password.
  await page.route('**/api/auth/status', route => route.fulfill({ json: { password_set: false, logged_in: false } }))
  let sent: unknown
  await page.route('**/api/auth/setup', (route) => {
    sent = route.request().postDataJSON()
    return route.fulfill({ status: 204 })
  })
  // A client-side navigation makes the guard ask from the browser, where the answer can be replaced.
  await page.goto('/status')
  await page.waitForLoadState('networkidle')
  await page.getByRole('link', { name: 'Overview', exact: true }).click()

  await expect(page.getByRole('heading', { name: 'Set a password' })).toBeVisible()
  const repeat = page.getByLabel('Repeat password')
  await expect(passwordField(page)).toHaveAttribute('autocomplete', 'new-password')
  const submit = page.getByRole('button', { name: 'Set a password' })
  await passwordField(page).fill('short')
  await repeat.fill('short')
  await submit.click()
  await expect(page.getByRole('alert')).toContainText('at least 10 characters')
  await passwordField(page).fill('long enough password')
  await repeat.fill('long enough passwort')
  await submit.click()
  await expect(page.getByRole('alert')).toContainText('do not match')
  expect(sent).toBeUndefined()
  await passwordField(page).fill('long enough password')
  await repeat.fill('long enough password')
  await submit.click()
  await expect.poll(() => sent).toEqual({ password: 'long enough password' })
})

test('logout ends the access, also for the Back button', async ({ page }) => {
  await logIn(page.request)
  await page.goto('/accounts')
  await page.waitForLoadState('networkidle')
  await page.getByRole('link', { name: 'Categories', exact: true }).click()
  await expect(page).toHaveURL('/categories')
  await profile(page).click()
  await page.getByRole('menuitem', { name: 'Log out' }).click()
  await expect(page).toHaveURL('/login')
  expect((await page.request.get('/api/accounts')).status()).toBe(401)
  await page.goBack()
  await expect(page).toHaveURL(/\/login/)
  await expect(logInButton(page)).toBeVisible()
})

test('a session that ends elsewhere leads to the login on the next request', async ({ page }) => {
  await logIn(page.request)
  await page.goto('/connections')
  await page.waitForLoadState('networkidle')
  expect((await page.request.post('/api/auth/logout', { data: {} })).status()).toBe(204)
  await page.getByRole('link', { name: 'Accounts', exact: true }).click()
  await atLogin(page, '/accounts')
  await expect(logInButton(page)).toBeVisible()
})

test('next never leads away from the app', async ({ page, baseURL }) => {
  const home = `${baseURL}/`
  await page.goto('/login?next=%2F%2Fevil.example%2F')
  await submitLogin(page)
  await expect(page).toHaveURL(home)
  // Logged in now: the guard sends a visit of /login straight on.
  for (const next of ['%2F%5Cevil.example', 'https%3A%2F%2Fevil.example', '%2F%09%2Fevil.example']) {
    await page.goto(`/login?next=${next}`)
    await expect(page).toHaveURL(home)
  }
})

test('change the password: this session stays, another one ends', async ({ page, browser, baseURL }) => {
  const other = await browser.newContext({ baseURL, storageState: { cookies: [], origins: [] } })
  await logIn(other.request)
  await logIn(page.request)
  const temporary = `${PASSWORD}-changed`
  const change = async (from: string, to: string) => {
    await profile(page).click()
    await page.getByRole('menuitem', { name: 'Change password' }).click()
    const dialog = page.getByRole('dialog')
    await dialog.getByLabel('Old password').fill(from)
    await dialog.getByLabel('New password').fill(to)
    await dialog.getByLabel('Repeat password').fill(to)
    await dialog.getByRole('button', { name: 'Save' }).click()
  }
  let changed = false
  try {
    await page.goto('/')
    await page.waitForLoadState('networkidle')
    await change('not-the-password', temporary)
    // A wrong old password is not a lost session.
    await expect(page.getByRole('dialog')).toContainText('The old password is wrong.')
    await expect(page).toHaveURL('/')
    await page.keyboard.press('Escape')

    await change(PASSWORD, temporary)
    await expect(page.getByRole('dialog')).toHaveCount(0)
    changed = true
    expect((await page.request.get('/api/accounts')).status()).toBe(200)
    expect((await other.request.get('/api/accounts')).status()).toBe(401)

    await change(temporary, PASSWORD)
    await expect(page.getByRole('dialog')).toHaveCount(0)
    changed = false
  } finally {
    if (changed) {
      await page.request.post('/api/auth/password', { data: { old_password: temporary, new_password: PASSWORD } })
    }
    // Changing the password ended the session the other specs share: give them a new one.
    await logIn(other.request)
    await other.storageState({ path: STATE })
    await other.close()
  }
})

test('manifest and icons are served without a session', async ({ page, request }) => {
  const response = await request.get('/manifest.webmanifest', { maxRedirects: 0 })
  expect(response.status()).toBe(200)
  expect(response.headers()['content-type']).toContain('application/manifest+json')
  const manifest = await response.json()
  expect(manifest).toMatchObject({ name: 'Ebbflow', display: 'standalone', start_url: '/', lang: 'de' })
  for (const src of [...manifest.icons.map((i: { src: string }) => i.src), '/apple-touch-icon.png']) {
    const icon = await request.get(src, { maxRedirects: 0 })
    expect(icon.status(), src).toBe(200)
    expect(icon.headers()['content-type'], src).toBe('image/png')
  }
  await page.goto('/login')
  await expect(page.locator('link[rel="manifest"]')).toHaveAttribute('href', '/manifest.webmanifest')
  await expect(page.locator('link[rel="apple-touch-icon"]')).toHaveAttribute('href', '/apple-touch-icon.png')
  await expect(page.locator('meta[name="theme-color"]')).toHaveCount(2)
})
