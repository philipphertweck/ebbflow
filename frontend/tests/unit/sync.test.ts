import { describe, expect, it } from 'vitest'
import type { components } from '~/types/api'
import type { Translate } from '~/utils/i18n'
import { deleteErrorText, isLive, liveRun, startErrorText, syncStatusLabel } from '~/utils/sync'

const t: Translate = (k, n) => n ? `${k} ${JSON.stringify(n)}` : k

type SyncRunOut = components['schemas']['SyncRunOut']
type ConnectionOut = components['schemas']['ConnectionOut']

const run = (status: SyncRunOut['status'], extra: Partial<SyncRunOut> = {}): SyncRunOut => ({
  id: 1,
  connection_id: 1,
  status,
  message: null,
  error: null,
  started_at: '2026-12-13T10:00:00Z',
  finished_at: null,
  ...extra
})
const conn = (last_run: SyncRunOut | null): ConnectionOut => ({
  id: 1,
  connector_id: 'demo',
  label: 'Demo',
  fields: {},
  last_run
})

describe('isLive', () => {
  it.each([
    ['running', true],
    ['awaiting_approval', true],
    ['awaiting_input', true],
    ['done', false],
    ['failed', false]
  ] as const)('%s -> %s', (status, expected) => {
    expect(isLive(status)).toBe(expected)
  })
})

describe('liveRun', () => {
  it('returns null without a last run', () => {
    expect(liveRun(conn(null))).toBeNull()
  })
  it.each(['running', 'awaiting_approval', 'awaiting_input'] as const)('returns a %s run', (s) => {
    const r = run(s)
    expect(liveRun(conn(r))).toBe(r)
  })
  it.each(['done', 'failed'] as const)('returns null for a %s run', (s) => {
    expect(liveRun(conn(run(s)))).toBeNull()
  })
})

describe('syncStatusLabel', () => {
  it('running', () => {
    expect(syncStatusLabel(t, run('running'))).toEqual({ text: 'sync.running', tone: 'info' })
  })
  it('awaiting_approval uses the message', () => {
    expect(syncStatusLabel(t, run('awaiting_approval', { message: 'Approve in the app' }))).toEqual({
      text: 'Approve in the app',
      tone: 'warning'
    })
  })
  it('awaiting_input uses the message', () => {
    expect(syncStatusLabel(t, run('awaiting_input', { message: 'Enter the TAN' }))).toEqual({
      text: 'Enter the TAN',
      tone: 'warning'
    })
  })
  it('done uses the message', () => {
    expect(syncStatusLabel(t, run('done', { message: '2 accounts synced' }))).toEqual({
      text: '2 accounts synced',
      tone: 'success'
    })
  })
  it('failed uses the error', () => {
    expect(syncStatusLabel(t, run('failed', { error: 'Login rejected' }))).toEqual({
      text: 'Login rejected',
      tone: 'error'
    })
  })
})

describe('server text is verbatim', () => {
  it('keeps quotes and angle brackets', () => {
    expect(syncStatusLabel(t, run('failed', { error: "DKB's <reason>" })).text).toBe("DKB's <reason>")
  })
  it('failed without error falls back', () => {
    expect(syncStatusLabel(t, run('failed')).text).toBe('sync.failed')
  })
  it('done without message falls back', () => {
    expect(syncStatusLabel(t, run('done')).text).toBe('sync.finished')
  })
})

describe('startErrorText', () => {
  it('409', () => expect(startErrorText(t, 409)).toBe('sync.alreadyRunning'))
  it('other', () => expect(startErrorText(t, 500)).toBe('sync.startFailed'))
})

describe('deleteErrorText', () => {
  it.each([
    [409, 'connections.deleteBusy'],
    [404, 'connections.deleteFailed'],
    [500, 'connections.deleteFailed']
  ])('%s -> %s', (status, key) => {
    expect(deleteErrorText(t, status)).toBe(key)
  })
})
