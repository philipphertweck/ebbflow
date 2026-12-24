import type { TransactionOut } from '~/utils/accounts'
import { intlLocale, type Translate } from '~/utils/i18n'
import { parseBalance } from '~/utils/imports'
import { sumMoney, toCents } from '~/utils/money'
import type { components } from '~/types/api'

type Schemas = components['schemas']

export type SplitOut = Schemas['SplitOut']
export interface SplitRow { category: string, amount: string } // category id or "none"

export const MIN_PARTS = 2
export const MAX_PARTS = 20

const unsigned = (amount: string) => amount.replace(/^-/, '')

// A part is typed without a sign; null when it is not a positive amount.
export function parsePart(input: string): string | null {
  const amount = parseBalance(input)
  return amount !== null && !amount.startsWith('-') && toCents(amount) > 0n ? amount : null
}

// What is still to assign, without the transaction's sign; negative when the parts are too much.
export function splitRemainder(amount: string, rows: SplitRow[]): string {
  return sumMoney([unsigned(amount), ...rows.map(r => `-${parsePart(r.amount) ?? '0'}`)])
}

// The request body's parts with the transaction's sign, or null while they cannot be saved.
export function splitParts(amount: string, rows: SplitRow[]) {
  if (rows.length < MIN_PARTS || rows.length > MAX_PARTS) return null
  if (toCents(splitRemainder(amount, rows)) !== 0n) return null
  const sign = amount.startsWith('-') ? '-' : ''
  const parts = []
  for (const row of rows) {
    const part = parsePart(row.amount)
    if (part === null) return null
    parts.push({ category_id: row.category === 'none' ? null : Number(row.category), amount: sign + part })
  }
  return parts
}

// A saved part as the text of its input.
export function splitRow(part: SplitOut, locale: string): SplitRow {
  const amount = unsigned(part.amount)
  return {
    category: part.category_id === null ? 'none' : String(part.category_id),
    amount: locale === 'de' ? amount.replace('.', ',') : amount
  }
}

export function sameParts(a: SplitOut[], b: SplitOut[]): boolean {
  return a.length === b.length && a.every((part, i) =>
    part.category_id === b[i]!.category_id && toCents(part.amount) === toCents(b[i]!.amount))
}

// Only what changed; an empty object when there is nothing to save.
export function transactionPatch(saved: Pick<TransactionOut, 'note' | 'tags'>, note: string, tags: string[]) {
  const body: Schemas['TransactionPatch'] = {}
  if (note.trim() !== (saved.note ?? '')) body.note = note.trim()
  const names = tags.map(tag => tag.trim()).filter(Boolean)
  if (JSON.stringify(names) !== JSON.stringify(saved.tags)) body.tags = names
  return body
}

// Consecutive transactions of one booking day; the list comes sorted by date.
export function groupByDay<T extends { booking_date: string }>(items: T[]): { date: string, items: T[] }[] {
  const days: { date: string, items: T[] }[] = []
  for (const item of items) {
    const last = days.at(-1)
    if (last?.date === item.booking_date) last.items.push(item)
    else days.push({ date: item.booking_date, items: [item] })
  }
  return days
}

// Both dates are "YYYY-MM-DD"; computed in UTC, so that no time zone shifts them.
export function dayHeading(t: Translate, date: string, today: string, locale: string): string {
  if (date === today) return t('transactions.today')
  const before = new Date(`${today}T00:00:00Z`)
  before.setUTCDate(before.getUTCDate() - 1)
  if (date === before.toISOString().slice(0, 10)) return t('transactions.yesterday')
  return new Intl.DateTimeFormat(intlLocale(locale), {
    weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC',
    year: date.slice(0, 4) === today.slice(0, 4) ? undefined : 'numeric'
  }).format(new Date(`${date}T00:00:00Z`))
}
