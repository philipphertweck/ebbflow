import type { components } from '~/types/api'

export type AccountOut = components['schemas']['AccountOut']
export type AccountKind = components['schemas']['AccountKind']
export type TransactionOut = components['schemas']['TransactionOut']
export type TransactionPage = components['schemas']['TransactionPage']

export const ACCOUNT_KIND_LABELS: Record<AccountKind, string> = {
  current: 'Current account',
  credit_card: 'Credit card',
  instant_savings: 'Instant-access savings',
  fixed_term: 'Fixed-term deposit',
  savings: 'Savings account',
  loan: 'Loan',
  depot: 'Depot',
  other: 'Other'
}

export function accountNote(a: AccountOut): string | null {
  if (!a.balance_available && !a.transactions_available) return 'no data'
  if (!a.transactions_available) return 'balance only'
  if (!a.balance_available) return 'no balance'
  return null
}

export type AccountPatch = components['schemas']['AccountPatch']

// Only changed fields: sending kind marks it user-set on the backend.
export function accountPatch(a: AccountOut, name: string, kind: AccountKind): AccountPatch {
  const body: AccountPatch = {}
  if (name !== (a.display_name ?? '')) body.display_name = name
  if (kind !== a.kind) body.kind = kind
  return body
}
