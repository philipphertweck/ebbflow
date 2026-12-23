import type { Translate } from '~/utils/i18n'
import type { components } from '~/types/api'

export type SyncRunOut = components['schemas']['SyncRunOut']
export type SyncStatus = components['schemas']['SyncStatus']
export type ConnectionOut = components['schemas']['ConnectionOut']

export function isLive(status: SyncStatus): boolean {
  return status === 'running' || status === 'awaiting_approval' || status === 'awaiting_input'
}

export function liveRun(conn: ConnectionOut): SyncRunOut | null {
  return conn.last_run && isLive(conn.last_run.status) ? conn.last_run : null
}

// Notes the frontend can word itself; an unknown one keeps the backend's English text.
const NOTES = ['depot_failed', 'depot_unexpected', 'depot_prices_missing', 'pending_payments', 'no_sepa_data']

export function syncResultText(t: Translate, r: components['schemas']['SyncResultOut']): string {
  const count = (key: string, n: number) => t(`sync.result.${key}`, { n })
  const text = [
    count('accounts', r.accounts),
    count('newTransactions', r.new_transactions),
    r.corrected_transactions && count('corrected', r.corrected_transactions),
    r.removed_splits && count('removedSplits', r.removed_splits),
    r.balance_only && count('balanceOnly', r.balance_only),
    r.without_balance && count('withoutBalance', r.without_balance)
  ].filter(Boolean).join(', ')
  if (!r.notes.length) return text
  const notes = r.notes.map(n => NOTES.includes(n.code) ? t(`sync.note.${n.code}`, n.params) : n.text)
  return `${text}. ${notes.join(' ')}`
}

export function syncStatusLabel(t: Translate, run: SyncRunOut): {
  text: string
  tone: 'info' | 'warning' | 'success' | 'error'
} {
  switch (run.status) {
    case 'running':
      return { text: t('sync.running'), tone: 'info' }
    case 'awaiting_approval':
    case 'awaiting_input':
      return { text: run.message ?? '', tone: 'warning' }
    case 'done':
      // runs from before the structured result only have the stored English text
      return {
        text: run.result ? syncResultText(t, run.result) : run.message ?? t('sync.finished'),
        tone: 'success'
      }
    default:
      return { text: run.error ?? t('sync.failed'), tone: 'error' }
  }
}

export function startErrorText(t: Translate, status: number): string {
  return t(status === 409 ? 'sync.alreadyRunning' : 'sync.startFailed')
}

export function deleteErrorText(t: Translate, status: number): string {
  return t(status === 409 ? 'connections.deleteBusy' : 'connections.deleteFailed')
}

// Runs `start` with a copy of the secrets and always empties the secrets afterwards.
export async function startSyncAndClear<T>(
  secrets: Record<string, string>,
  start: (copy: Record<string, string>) => Promise<T>
): Promise<T> {
  try {
    return await start({ ...secrets })
  } finally {
    for (const key of Object.keys(secrets)) secrets[key] = ''
  }
}
