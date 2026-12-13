import { defineConfig } from '@playwright/test'

// Runs against an already started stack (docker compose up); starts no servers itself.
export default defineConfig({
  testDir: 'tests/e2e',
  workers: 1,
  use: { baseURL: process.env.E2E_BASE_URL ?? 'http://127.0.0.1:3000' }
})
