import type { components } from '~/types/api'

export type CapitalIncomeOut = components['schemas']['CapitalIncomeOut']

// The year of the URL, if the API accepts it.
export function yearParam(value: unknown, currentYear: number): number | undefined {
  if (typeof value !== 'string' || !/^\d{4}$/.test(value)) return undefined
  const year = Number(value)
  return year >= 1970 && year <= currentYear + 1 ? year : undefined
}
