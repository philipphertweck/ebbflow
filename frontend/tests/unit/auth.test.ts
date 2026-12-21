import { describe, expect, it } from 'vitest'
import { authErrorText, authRedirect, isSessionLost, loginPath, newPasswordProblem, safeNext } from '~/utils/auth'

const t = (key: string, named?: Record<string, unknown>) => named ? `${key} ${Object.values(named).join()}` : key
const at = (fullPath: string, next?: unknown) => ({ path: fullPath.split('?')[0]!, fullPath, query: { next } })
const user = { password_set: true, logged_in: true }
const visitor = { password_set: true, logged_in: false }

describe('safeNext', () => {
  it('keeps internal paths with their query', () => {
    for (const path of ['/', '/accounts', '/transactions?q=a+b&from=2026-01-01', '/.//still-this-host']) {
      expect(safeNext(path)).toBe(path)
    }
  })
  it('turns everything else into the start page', () => {
    for (const next of [
      '//evil.example', '/\\evil.example', '\\\\evil.example', 'https://evil.example', 'javascript:alert(1)',
      'accounts', ' /accounts', '/\t/evil.example', '/\n/evil.example', '/\r/evil.example', '', undefined, null,
      ['/a', '/b']
    ]) {
      expect(safeNext(next), JSON.stringify(next)).toBe('/')
    }
  })
})

describe('route guard', () => {
  it('sends a visitor to the login and remembers where to', () => {
    expect(authRedirect(at('/transactions?q=x'), visitor)).toBe('/login?next=%2Ftransactions%3Fq%3Dx')
    expect(authRedirect(at('/'), visitor)).toBe('/login')
    expect(loginPath('/accounts')).toBe('/login?next=%2Faccounts')
  })
  it('lets a logged-in user pass', () => expect(authRedirect(at('/accounts'), user)).toBeNull())
  it('keeps /login and /status open', () => {
    for (const status of [visitor, null]) {
      for (const path of ['/login', '/login/', '/status', '/status/']) expect(authRedirect(at(path), status)).toBeNull()
    }
    expect(authRedirect(at('/status'), user)).toBeNull()
  })
  it('sends a logged-in visitor of /login on, but never outside', () => {
    expect(authRedirect(at('/login', '/accounts'), user)).toBe('/accounts')
    expect(authRedirect(at('/login'), user)).toBe('/')
    expect(authRedirect(at('/login', '//evil.example'), user)).toBe('/')
  })
  it('without an answer from the backend goes to /login, which then stays (no loop)', () => {
    expect(authRedirect(at('/accounts'), null)).toBe('/login?next=%2Faccounts')
    expect(authRedirect(at('/login', '/accounts'), null)).toBeNull()
  })
})

describe('isSessionLost', () => {
  const response = (status: number, body: string) => new Response(body, { status })
  it('is the backend\'s "Not logged in" and nothing else', async () => {
    expect(await isSessionLost(response(401, '{"detail":"Not logged in"}'))).toBe(true)
    expect(await isSessionLost(response(401, '{"detail":"Wrong password"}'))).toBe(false)
    expect(await isSessionLost(response(401, 'no json'))).toBe(false)
    expect(await isSessionLost(response(200, '{"detail":"Not logged in"}'))).toBe(false)
  })
  it('leaves the body readable for the caller', async () => {
    const r = response(401, '{"detail":"Not logged in"}')
    await isSessionLost(r)
    expect(await r.json()).toEqual({ detail: 'Not logged in' })
  })
})

describe('newPasswordProblem', () => {
  it('wants ten characters, counted like the backend, and a matching repeat', () => {
    expect(newPasswordProblem('123456789', '123456789')).toBe('auth.tooShort')
    expect(newPasswordProblem('😀'.repeat(9), '😀'.repeat(9))).toBe('auth.tooShort')
    expect(newPasswordProblem('1234567890', '1234567891')).toBe('auth.mismatch')
    expect(newPasswordProblem('1234567890', '1234567890')).toBeNull()
  })
})

describe('authErrorText', () => {
  const locked = (retryAfter: string) => ({
    statusCode: 429, response: new Response('', { status: 429, headers: { 'Retry-After': retryAfter } })
  })
  it('names the reason', () => {
    expect(authErrorText(t, { statusCode: 401 })).toBe('auth.wrongPassword')
    expect(authErrorText(t, { statusCode: 409 })).toBe('auth.stateChanged')
    expect(authErrorText(t, { statusCode: 502 })).toBe('auth.failed')
  })
  it('says how long a lock lasts', () => {
    expect(authErrorText(t, locked('30'))).toBe('auth.locked auth.seconds 30')
    expect(authErrorText(t, locked('90'))).toBe('auth.locked auth.minutes 2')
    expect(authErrorText(t, locked('900'))).toBe('auth.locked auth.minutes 15')
  })
})
