import { defineConfig } from '@playwright/test'
import { STATE } from './tests/e2e/login'

// Runs against an already started stack (docker compose up); starts no servers itself.
export default defineConfig({
  testDir: 'tests/e2e',
  workers: 1,
  // Demo approval takes 3 s, plus reload and 1-2 s polling: the 5 s default is too tight on slow CI.
  expect: { timeout: 20_000 },
  use: { locale: 'en-US', baseURL: process.env.E2E_BASE_URL ?? 'http://127.0.0.1:3000' },
  // "setup" logs in once; every spec starts with that session.
  projects: [
    { name: 'setup', testMatch: 'auth.setup.ts' },
    { name: 'e2e', use: { storageState: STATE }, dependencies: ['setup'] }
  ]
})
