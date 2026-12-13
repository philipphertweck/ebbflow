import type { components } from '~/types/api'

type Schemas = components['schemas']

// HTTP status of a failed $fetch call (0 when there was no response).
export function errorStatus(e: unknown): number {
  return (e as { statusCode?: number })?.statusCode ?? 0
}

// Readable text from a FastAPI error: 422 detail is a list of {msg}, 404/409 a plain string.
export function errorDetail(e: unknown, fallback: string): string {
  const detail = (e as { data?: { detail?: unknown } })?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map(d => d?.msg).filter(Boolean).join('; ') || fallback
  return fallback
}

export function useApi() {
  return {
    createConnection: (body: Schemas['ConnectionCreate']) =>
      $fetch<Schemas['ConnectionOut']>('/api/connections', { method: 'POST', body }),
    startSync: (connectionId: number, body: Schemas['SyncStart']) =>
      $fetch<Schemas['SyncStarted']>(`/api/connections/${connectionId}/sync`, { method: 'POST', body }),
    syncRun: (runId: number) => $fetch<Schemas['SyncRunOut']>(`/api/sync-runs/${runId}`),
    answer: (runId: number, body: Schemas['AnswerIn']) =>
      $fetch(`/api/sync-runs/${runId}/answer`, { method: 'POST', body })
  }
}
