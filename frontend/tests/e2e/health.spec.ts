import { execSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

const repoRoot = fileURLToPath(new URL('../../..', import.meta.url))
const compose = (args: string) => execSync(`docker compose ${args}`, { cwd: repoRoot, stdio: 'pipe' })

const healthUrl = `${process.env.E2E_BACKEND_URL ?? 'http://127.0.0.1:8010'}/api/health`
async function waitForBackend() {
  await expect.poll(() => fetch(healthUrl).then(r => r.status, () => 0), { timeout: 60_000 }).toBe(200)
}

// The status page is open to everyone: no session needed, also while database or backend are down.
test.use({ storageState: { cookies: [], origins: [] } })

// The failure states stop containers, so the order matters.
test.describe.configure({ mode: 'serial', timeout: 60_000 })

test.afterAll(async () => {
  test.setTimeout(120_000)
  // --wait blocks until db and backend (healthcheck) are healthy.
  compose('up -d --wait db backend')
  await waitForBackend()
})

test('all up: backend and database are running', async ({ page }) => {
  await page.goto('/status')
  await expect(page.getByText('Backend and database are running')).toBeVisible()
})

test('database stopped: backend reports database unreachable', async ({ page }) => {
  compose('stop db')
  await page.goto('/status')
  await expect(page.getByText('Backend is running, database is unreachable')).toBeVisible()
})

test('backend stopped: proxy reports backend not reachable', async ({ page }) => {
  compose('stop backend')
  await page.goto('/status')
  await expect(page.getByText('Backend is not reachable')).toBeVisible()
})
