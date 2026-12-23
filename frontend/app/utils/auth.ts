import { errorStatus } from '~/utils/errors'
import type { Translate } from '~/utils/i18n'
import type { components } from '~/types/api'

export type AuthStatus = components['schemas']['AuthStatus']

// Only paths of this app may be returned to: "//host" and "/\host" leave it, and browsers drop
// tabs and newlines, which would turn "/<tab>/host" into "//host". Dot segments ("/.//host") turn
// into "//host" only when parsed, so the parsed form is what gets checked and returned.
export function safeNext(next: unknown): string {
  if (typeof next !== 'string' || !/^\/(?![/\\])\P{Cc}*$/u.test(next)) return '/'
  const base = 'http://internal.invalid'
  const url = new URL(next, base)
  if (url.origin !== base || url.pathname.startsWith('//')) return '/'
  return url.pathname + url.search + url.hash
}

export function loginPath(fullPath: string): string {
  return fullPath === '/' ? '/login' : `/login?next=${encodeURIComponent(fullPath)}`
}

// Where the route guard sends a visitor, or null to let them pass. `status` is null when the
// backend did not answer: then /login stays put (it shows why), so there is no redirect loop.
export function authRedirect(
  to: { path: string, fullPath: string, query: { next?: unknown } },
  status: AuthStatus | null
): string | null {
  const path = to.path.replace(/(.)\/$/, '$1')
  if (path === '/status') return null // shows /api/health only, which is public
  if (path === '/login') return status?.logged_in ? safeNext(to.query.next) : null
  return status?.logged_in ? null : loginPath(to.fullPath)
}

// A 401 also means "wrong password"; only this one says the session is gone.
export async function isSessionLost(response: Response): Promise<boolean> {
  if (response.status !== 401) return false
  const body = await response.clone().json().catch(() => null)
  return body?.detail === 'Not logged in'
}

// Counted like the backend does: in code points, not UTF-16 units.
export function newPasswordProblem(password: string, repeat: string): 'auth.tooShort' | 'auth.mismatch' | null {
  if ([...password].length < 10) return 'auth.tooShort'
  return password === repeat ? null : 'auth.mismatch'
}

export function authErrorText(t: Translate, e: unknown): string {
  switch (errorStatus(e)) {
    case 401:
      return t('auth.wrongPassword')
    case 409:
      return t('auth.stateChanged')
    case 429: {
      const header = (e as { response?: Response }).response?.headers.get('retry-after')
      const seconds = Number(header) || 30
      const wait = seconds < 60
        ? t('auth.seconds', { n: seconds })
        : t('auth.minutes', { n: Math.ceil(seconds / 60) })
      return t('auth.locked', { time: wait })
    }
    default:
      return t('auth.failed')
  }
}
