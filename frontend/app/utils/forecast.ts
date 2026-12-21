import type { AccountKind, AccountOut } from '~/utils/accounts'
import { filterQuery, NO_FILTERS } from '~/utils/filters'
import { sumMoney, toCents } from '~/utils/money'
import type { components } from '~/types/api'

export type ForecastOut = components['schemas']['ForecastOut']
export type RecurringOut = components['schemas']['RecurringOut']
export type RecurringItemOut = components['schemas']['RecurringItemOut']

// The accounts the backend's forecast covers: the money daily life runs on.
const COVERED: AccountKind[] = ['current', 'credit_card']

export function coveredAccounts(accounts: AccountOut[], currency: string): AccountOut[] {
  return accounts.filter(a => COVERED.includes(a.kind) && a.currency === currency)
}

// Without a single balance the forecast starts at a meaningless zero.
export function hasCoveredBalance(accounts: AccountOut[], currency: string): boolean {
  return coveredAccounts(accounts, currency).some(a => a.balance !== null)
}

export function firstNegative<T extends { balance: string }>(points: T[]): T | undefined {
  return points.find(p => toCents(p.balance) < 0n)
}

export function monthlyTotal(items: RecurringItemOut[], direction: RecurringItemOut['direction']): string {
  return sumMoney(items.filter(i => !i.dismissed && i.direction === direction).map(i => i.monthly_amount))
}

export function contractLink(item: { account_id: number, name: string }) {
  return {
    path: '/transactions',
    // The search box takes at most 100 characters.
    query: filterQuery({ ...NO_FILTERS, account: String(item.account_id), q: item.name.slice(0, 100) })
  }
}
