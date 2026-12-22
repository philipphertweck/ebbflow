import type { Translate } from '~/utils/i18n'
import type { components } from '~/types/api'

type Schemas = components['schemas']

export type ColumnMapping = Schemas['ColumnMapping']
export type ImportPreviewOut = Schemas['ImportPreviewOut']
export type ImportOut = Schemas['ImportOut']
export type DateFormat = NonNullable<ImportPreviewOut['date_format']>
export type DecimalMark = NonNullable<ImportPreviewOut['decimal']>
export type ColumnField = Exclude<keyof ColumnMapping, 'purpose'>
export type RowError = Schemas['ImportErrorOut']

export const MAX_FILE_BYTES = 5 * 1024 * 1024 // the backend's limit

// i18n keys under import.dateFormat (the formats themselves contain dots).
export const DATE_FORMATS: Record<DateFormat, string> = {
  'dd.mm.yyyy': 'dmy', 'dd.mm.yy': 'dmyShort', 'yyyy-mm-dd': 'iso', 'dd/mm/yyyy': 'slash'
}

// The backend's messages (csv_import.py, api/imports.py) and their keys under import.message.
export const IMPORT_MESSAGES: Record<string, string> = {
  'Missing date': 'missingDate',
  'Unreadable date': 'unreadableDate',
  'Date out of range': 'dateRange',
  'Missing amount': 'missingAmount',
  'Unreadable amount': 'unreadableAmount',
  'More than two decimals': 'decimals',
  'Amount too large': 'amountTooLarge',
  'Both debit and credit are filled': 'debitAndCredit',
  'Too many cells': 'tooManyCells',
  'Currency differs from the account': 'currency',
  'The file is larger than 5 MB': 'tooLarge',
  'The file cannot be read as CSV text': 'unreadable',
  'The file has more than 50,000 rows': 'tooManyRows',
  'Too many columns (at most 200)': 'tooManyColumns',
  'No header row with transactions below it found': 'noHeader',
  'The mapping names a column the file does not have': 'unknownColumn',
  'Choose the date and the amount columns': 'incomplete',
  'Unknown CSV account': 'unknownAccount'
}

export function importMessage(t: Translate, message: string): string {
  const key = IMPORT_MESSAGES[message]
  return key ? t(`import.message.${key}`) : message
}

export function rowErrorText(t: Translate, e: RowError): string {
  const message = importMessage(t, e.message)
  return e.column
    ? t('import.errorColumn', { line: e.line, column: e.column, message })
    : t('import.errorLine', { line: e.line, message })
}

// The row errors of a refused import (422); line and column are not in the OpenAPI schema.
export function rowErrors(e: unknown): RowError[] {
  const detail = (e as { data?: { detail?: unknown } })?.data?.detail
  if (!Array.isArray(detail)) return []
  return detail
    .filter(d => typeof d?.line === 'number')
    .map(d => ({ line: d.line, column: d.column ?? null, message: d.msg }))
}

export function mappingComplete(m: ColumnMapping): boolean {
  return Boolean(m.date && (m.amount || (m.debit && m.credit)))
}

export function canImport(preview: ImportPreviewOut, mapping: ColumnMapping): boolean {
  return mappingComplete(mapping) && !preview.decimal_ambiguous && preview.decimal !== null
    && !preview.errors.length && preview.total > 0
}

// A typed balance in German or English style as a decimal string; null when it is neither.
// "1.234" and "1,234" are thousands: money has no three decimals.
export function parseBalance(input: string): string | null {
  const text = input.replace(/[\s€]/g, '').replace('−', '-')
  const m = /^([+-]?)(.*)$/.exec(text)!
  const number = /^(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{1,2})?$/.test(m[2]!)
    ? m[2]!.replaceAll('.', '').replace(',', '.')
    : /^(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?$/.test(m[2]!)
      ? m[2]!.replaceAll(',', '')
      : null
  if (number === null || number.split('.')[0]!.length > 12) return null
  return m[1] === '-' ? `-${number}` : number
}

// Today in the browser's time zone, as the value of a date input.
export function localToday(now = new Date()): string {
  const two = (n: number) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`
}

// Returns a "start": each call gives a check that stays true until the next call, so that a late
// answer to an older request is dropped.
export function createSequence(): () => () => boolean {
  let latest = 0
  return () => {
    const mine = ++latest
    return () => mine === latest
  }
}

export function readBase64(file: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).replace(/^[^,]*,/, ''))
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(file)
  })
}
