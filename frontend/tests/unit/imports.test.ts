// @vitest-environment happy-dom
import { describe, expect, it } from 'vitest'
import de from '../../i18n/locales/de.json'
import en from '../../i18n/locales/en.json'
import {
  DATE_FORMATS, IMPORT_MESSAGES, canImport, createSequence, importMessage, localToday, mappingComplete,
  parseBalance, readBase64, rowErrorText, rowErrors, type ImportPreviewOut
} from '~/utils/imports'

const t = (key: string, named?: Record<string, unknown>) => (named ? `${key} ${JSON.stringify(named)}` : key)

describe('parseBalance', () => {
  it.each([
    ['1234', '1234'], ['1.234,56', '1234.56'], ['1,234.56', '1234.56'], ['12,5', '12.5'], ['12.50', '12.50'],
    ['1.234', '1234'], ['1,234', '1234'], ['1.234.567,00', '1234567.00'], [' -1 234,56 € ', '-1234.56'],
    ['−5,00', '-5.00'], ['+5', '5'], ['0', '0'], ['999999999999,99', '999999999999.99']
  ])('reads %s as %s', (input, expected) => expect(parseBalance(input)).toBe(expected))

  it.each(['', 'abc', '12,345.6,7', '1,2345', '12.34.56', '1.23,45', '1,2.3', '--1', '1e5', '1000000000000'])(
    'refuses %j', input => expect(parseBalance(input)).toBeNull()
  )
})

describe('mapping and preview', () => {
  it('needs a date and an amount or both debit and credit', () => {
    expect(mappingComplete({ date: 'd', amount: 'a' })).toBe(true)
    expect(mappingComplete({ date: 'd', debit: 's', credit: 'h' })).toBe(true)
    expect(mappingComplete({ date: 'd', debit: 's' })).toBe(false)
    expect(mappingComplete({ amount: 'a' })).toBe(false)
  })

  it('allows the import only for a readable, unambiguous file', () => {
    const ok = { decimal: ',', decimal_ambiguous: false, errors: [], total: 2 } as unknown as ImportPreviewOut
    const mapping = { date: 'd', amount: 'a' }
    expect(canImport(ok, mapping)).toBe(true)
    expect(canImport(ok, {})).toBe(false)
    expect(canImport({ ...ok, decimal: null, decimal_ambiguous: true }, mapping)).toBe(false)
    expect(canImport({ ...ok, errors: [{ line: 2, column: null, message: 'x' }] }, mapping)).toBe(false)
    expect(canImport({ ...ok, total: 0 }, mapping)).toBe(false)
  })
})

describe('messages', () => {
  it('translates known messages and keeps the others', () => {
    expect(importMessage(t, 'Unreadable amount')).toBe('import.message.unreadableAmount')
    expect(importMessage(t, 'Something new')).toBe('Something new')
  })

  it('names line and column', () => {
    expect(rowErrorText(t, { line: 3, column: 'Betrag', message: 'x' })).toContain('import.errorColumn')
    expect(rowErrorText(t, { line: 3, column: null, message: 'x' })).toContain('import.errorLine')
  })

  it('has a text for every mapped message and date format', () => {
    for (const locale of [de, en]) {
      const messages = locale.import.message as Record<string, string>
      expect(Object.keys(messages).sort()).toEqual(Object.values(IMPORT_MESSAGES).sort())
      expect(Object.keys(locale.import.dateFormat).sort()).toEqual(Object.values(DATE_FORMATS).sort())
    }
  })

  it('has zero, one and many forms for every count', () => {
    for (const locale of [de, en]) {
      for (const key of ['rows', 'skipped', 'new', 'duplicates', 'skippedRows'] as const) {
        expect(locale.import[key].split('|'), key).toHaveLength(3)
      }
    }
  })

  it('takes the row errors of a refused import', () => {
    const e = { data: { detail: [{ loc: ['body', 'content'], msg: 'Missing date', line: 4, column: 'Datum' }] } }
    expect(rowErrors(e)).toEqual([{ line: 4, column: 'Datum', message: 'Missing date' }])
    expect(rowErrors({ data: { detail: [{ msg: 'No header' }] } })).toEqual([])
    expect(rowErrors({ data: { detail: 'Unknown CSV account' } })).toEqual([])
  })
})

describe('helpers', () => {
  it('keeps only the newest request current', () => {
    const next = createSequence()
    const first = next()
    expect(first()).toBe(true)
    const second = next()
    expect([first(), second()]).toEqual([false, true])
  })

  it('formats today in local time', () => {
    expect(localToday(new Date(2026, 0, 5, 23, 59))).toBe('2026-01-05')
  })

  it('reads a file as plain base64, byte for byte', async () => {
    expect(await readBase64(new Blob([new Uint8Array([0xe4, 0x3b, 0x31])]))).toBe('5Dsx')
    expect(await readBase64(new Blob([]))).toBe('')
  })
})
