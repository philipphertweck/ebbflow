import { parseBalance } from '~/utils/imports'
import { toCents } from '~/utils/money'
import type { Translate } from '~/utils/i18n'
import type { components } from '~/types/api'

type Schemas = components['schemas']

export type BudgetsOut = Schemas['BudgetsOut']
export type BudgetStatusOut = Schemas['BudgetStatusOut']
export type GoalOut = Schemas['GoalOut']

// A typed amount (German or English) as a decimal string; null when it is unreadable or too small.
export function parseAmount(input: string, zeroAllowed = false): string | null {
  const amount = parseBalance(input)
  if (amount === null) return null
  const cents = toCents(amount)
  return cents > 0n || (zeroAllowed && cents === 0n) ? amount : null
}

// A stored amount as the text of an input, so that parseAmount reads it back.
export function amountInput(amount: string, locale: string): string {
  return locale === 'en' ? amount : amount.replace('.', ',')
}

export const isOver = (b: { remaining: string }) => toCents(b.remaining) < 0n

// A ratio for bar widths and ordering only; never shown as money.
export function usedPercent(spent: string, amount: string): number {
  return Math.max(0, Number(spent) / Number(amount) * 100)
}

export function closestBudgets(items: BudgetStatusOut[], count = 3): BudgetStatusOut[] {
  return [...items]
    .sort((a, b) => usedPercent(b.spent, b.amount) - usedPercent(a.spent, a.amount))
    .slice(0, count)
}

export function goalErrorText(t: Translate, status: number): string {
  if (status === 409) return t('goals.accountTaken')
  // The dialog validates the fields itself, so a 422 means the account is gone.
  if (status === 422) return t('goals.invalid')
  return t('goals.saveFailed')
}
