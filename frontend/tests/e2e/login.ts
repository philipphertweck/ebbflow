import { expect, type APIRequestContext } from '@playwright/test'
import { fileURLToPath } from 'node:url'

export const PASSWORD = process.env.E2E_PASSWORD ?? 'ebbflow-e2e-password'
export const STATE = fileURLToPath(new URL('./.auth/state.json', import.meta.url))

// Sets the password on a fresh database, logs in otherwise. Never resets one it does not know.
export async function logIn(request: APIRequestContext) {
  const status = await (await request.get('/api/auth/status')).json()
  const url = status.password_set ? '/api/auth/login' : '/api/auth/setup'
  const response = await request.post(url, { data: { password: PASSWORD } })
  expect(response.status(), 'Cannot log in. If this stack has a password of its own, pass it as E2E_PASSWORD '
    + '(or run the tests against a fresh database).').toBe(204)
}
