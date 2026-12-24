import { realpathSync } from 'node:fs'
import { createRequire } from 'node:module'
import { describe, expect, it } from 'vitest'
import de from '../../i18n/locales/de.json'
import en from '../../i18n/locales/en.json'
import type { components } from '~/types/api'
import type { Translate } from '~/utils/i18n'
import { deleteErrorText, isLive, liveRun, startErrorText, syncResultText, syncStatusLabel } from '~/utils/sync'

const t: Translate = (k, n) => n ? `${k} ${JSON.stringify(n)}` : k

type SyncRunOut = components['schemas']['SyncRunOut']
type ConnectionOut = components['schemas']['ConnectionOut']

const run = (status: SyncRunOut['status'], extra: Partial<SyncRunOut> = {}): SyncRunOut => ({
  id: 1,
  connection_id: 1,
  status,
  message: null,
  result: null,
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

// The plural rules that run in the app; vue-i18n is a dependency of the i18n module, not of the project.
const { createI18n } = createRequire(`${realpathSync('node_modules/@nuxtjs/i18n')}/package.json`)('vue-i18n')

describe('syncResultText', () => {
  const result = (extra: Partial<components['schemas']['SyncResultOut']> = {}) => ({
    accounts: 5,
    new_transactions: 805,
    corrected_transactions: 0,
    removed_splits: 0,
    balance_only: 2,
    without_balance: 0,
    notes: [],
    ...extra
  })
  const real = (locale: 'de' | 'en') =>
    createI18n({ legacy: false, locale, messages: { de, en } }).global.t as unknown as Translate

  it('words the facts in German and leaves out what is zero', () => {
    expect(syncResultText(real('de'), result()))
      .toBe('5 Konten, 805 neue Buchungen, 2 Konten nur mit Kontostand')
  })
  it.each([
    ['de', '1 Konto, 0 neue Buchungen', '1 Konto, 1 neue Buchung'],
    ['en', '1 account, 0 new transactions', '1 account, 1 new transaction']
  ] as const)('plural forms (%s)', (locale, none, one) => {
    const single = { accounts: 1, balance_only: 0 }
    expect(syncResultText(real(locale), result({ ...single, new_transactions: 0 }))).toBe(none)
    expect(syncResultText(real(locale), result({ ...single, new_transactions: 1 }))).toBe(one)
  })
  it('translates known notes and keeps the text of unknown ones', () => {
    const notes = [
      { code: 'pending_payments', text: 'x', params: { n: 3 } },
      { code: 'no_sepa_data', text: 'x', params: { name: 'Giro {x} | y' } },
      { code: 'from_the_future', text: 'Something new.', params: {} }
    ]
    expect(syncResultText(real('de'), result({ balance_only: 0, notes }))).toBe(
      '5 Konten, 805 neue Buchungen. Noch nicht enthaltene offene Zahlungen: 3. '
      + 'Giro {x} | y: Die DKB liefert keine SEPA-Kontodaten, Kontostand und Buchungen wurden übersprungen. Something new.'
    )
  })
  it('is what a finished run shows, rather than the stored English text', () => {
    expect(syncStatusLabel(real('de'), run('done', { message: '5 accounts', result: result() })).text)
      .toMatch(/^5 Konten/)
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
