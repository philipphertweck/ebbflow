import { toCents } from '~/utils/money'

export type BoardRow = { date: string, name: string, account: string, amount: string, after: string | null }

// The row to notice: the next money coming in. -1 without one.
export function signalRow(rows: Pick<BoardRow, 'amount'>[]): number {
  return rows.findIndex(r => toCents(r.amount) > 0n)
}

// "2026-12-28" -> "28.12." (de) / "28/12" (en)
export function formatDayMonth(iso: string, locale: string): string {
  const [, m, d] = iso.slice(0, 10).split('-')
  return locale === 'en' ? `${d}/${m}` : `${d}.${m}.`
}
