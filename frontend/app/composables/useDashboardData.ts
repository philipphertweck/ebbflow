import type { AccountOut } from '~/utils/accounts'
import type { BalancesOut, CategoryOut, OverviewMonthsOut } from '~/utils/categories'
import type { ForecastOut, RecurringOut } from '~/utils/forecast'

// Requests that several blocks share: one key each, so that each is made once. On the server a key
// alone is not enough: a later block would ask again without these two.
const ONCE = {
  dedupe: 'defer' as const,
  getCachedData: (key: string, app: ReturnType<typeof useNuxtApp>) =>
    import.meta.server || app.isHydrating ? app.payload.data[key] : undefined
}

export const useDashAccounts = () =>
  useFetch<AccountOut[]>('/api/accounts', { ...ONCE, key: 'dash-accounts', default: () => [] })
export const useDashCategories = () =>
  useFetch<CategoryOut[]>('/api/categories', { ...ONCE, key: 'dash-categories', default: () => [] })
export const useDashMonths = () =>
  useFetch<OverviewMonthsOut>('/api/overview/months', { ...ONCE, key: 'dash-months', query: { months: 12 } })
export const useDashBalances = () =>
  useFetch<BalancesOut>('/api/overview/balances', { ...ONCE, key: 'dash-balances', query: { days: 365 } })
// The same accounts and arithmetic as the forecast, so that the curve ends where the forecast starts.
export const useDashCoveredBalances = () => useFetch<BalancesOut>('/api/overview/balances', {
  ...ONCE, key: 'dash-balances-covered', query: { days: 30, covered: true }
})
export const useDashForecast = () => useFetch<ForecastOut>('/api/forecast', { ...ONCE, key: 'dash-forecast' })
export const useDashRecurring = () => useFetch<RecurringOut>('/api/recurring', { ...ONCE, key: 'dash-recurring' })
