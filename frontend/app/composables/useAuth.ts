import type { AuthStatus } from '~/utils/auth'

export const useAuth = () => useState<AuthStatus | null>('auth', () => null)

export async function fetchAuthStatus(): Promise<AuthStatus | null> {
  const event = import.meta.server ? useRequestEvent() : undefined
  try {
    const response = await useRequestFetch().raw<AuthStatus>('/api/auth/status')
    // During SSR this is the first call that uses the session, so the backend slides it here:
    // the browser's cookie has to slide too.
    for (const cookie of event ? response.headers.getSetCookie() : []) {
      event!.node.res.appendHeader('set-cookie', cookie)
    }
    return response._data ?? null
  } catch {
    return null
  }
}
