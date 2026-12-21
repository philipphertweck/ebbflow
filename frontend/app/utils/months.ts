import { intlLocale } from '~/utils/i18n'

// "2026-02" -> the first and last day, for the transaction date filter.
export function monthRange(month: string): { from: string, to: string } {
  const [y, m] = month.split('-').map(Number) as [number, number]
  const last = new Date(Date.UTC(y, m, 0)).getUTCDate()
  return { from: `${month}-01`, to: `${month}-${last}` }
}

// Accepts "2026-02" and "2026-02-13".
export function formatMonth(iso: string, locale: string, month: 'long' | 'short', year = true): string {
  return new Intl.DateTimeFormat(intlLocale(locale), { month, year: year ? 'numeric' : undefined, timeZone: 'UTC' })
    .format(new Date(`${iso.slice(0, 7)}-01T00:00:00Z`))
}
