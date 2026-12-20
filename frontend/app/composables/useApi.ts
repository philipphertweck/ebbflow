import type { components } from '~/types/api'

type Schemas = components['schemas']

export function useApi() {
  return {
    connections: () => $fetch<Schemas['ConnectionOut'][]>('/api/connections'),
    createConnection: (body: Schemas['ConnectionCreate']) =>
      $fetch<Schemas['ConnectionOut']>('/api/connections', { method: 'POST', body }),
    startSync: (connectionId: number, body: Schemas['SyncStart']) =>
      $fetch<Schemas['SyncStarted']>(`/api/connections/${connectionId}/sync`, { method: 'POST', body }),
    deleteConnection: (id: number) =>
      $fetch(`/api/connections/${id}`, { method: 'DELETE', body: {} }), // body makes it application/json
    syncRun: (runId: number) => $fetch<Schemas['SyncRunOut']>(`/api/sync-runs/${runId}`),
    answer: (runId: number, body: Schemas['AnswerIn']) =>
      $fetch(`/api/sync-runs/${runId}/answer`, { method: 'POST', body }),
    patchAccount: (id: number, body: Schemas['AccountPatch']) =>
      $fetch<Schemas['AccountOut']>(`/api/accounts/${id}`, { method: 'PATCH', body })
  }
}
