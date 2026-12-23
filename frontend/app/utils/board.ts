import type { AccountOut } from '~/utils/accounts'
import { coveredAccounts, hasCoveredBalance, type ForecastOut } from '~/utils/forecast'
import { toCents } from '~/utils/money'

export type BoardRow = { date: string, name: string, account: string, amount: string, after: string | null }

// The row to notice: the largest amount coming in (the salary, not the interest). -1 without one.
export function signalRow(rows: Pick<BoardRow, 'amount'>[]): number {
  let best = -1
  let max = 0n
  rows.forEach((row, i) => {
    const cents = toCents(row.amount)
    if (cents > max) [best, max] = [i, cents]
  })
  return best
}

// The forecast's payments with the balance after each day: only the last row of a day carries it.
export function boardRows(forecast: ForecastOut, accounts: AccountOut[]): BoardRow[] {
  const names = new Map(accounts.map(a => [a.id, a.name]))
  const known = hasCoveredBalance(accounts, forecast.currency)
  const covered = new Set(coveredAccounts(accounts, forecast.currency).map(a => a.id))
  const balances = new Map(forecast.points.map(p => [p.date, p.balance]))
  // Today's point is the real balance: what is still due today shows in tomorrow's.
  const day = (date: string) => date === forecast.points[0]?.date ? forecast.points[1]?.date ?? date : date
  return forecast.upcoming.map((u, i, all) => {
    const last = !all[i + 1] || day(all[i + 1]!.date) !== day(u.date)
    return {
      date: u.date,
      name: u.name,
      account: names.get(u.account_id) ?? '',
      amount: u.amount,
      after: last && known && covered.has(u.account_id) ? balances.get(day(u.date)) ?? null : null
    }
  })
}

// "2026-12-28" -> "28.12." (de) / "28/12" (en)
export function formatDayMonth(iso: string, locale: string): string {
  const [, m, d] = iso.slice(0, 10).split('-')
  return locale === 'en' ? `${d}/${m}` : `${d}.${m}.`
}
