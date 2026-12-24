import type { Translate } from '~/utils/i18n'
import { sumMoney } from '~/utils/money'
import type { components } from '~/types/api'

export type AccountOut = components['schemas']['AccountOut']
export type AccountKind = components['schemas']['AccountKind']
export type TransactionOut = components['schemas']['TransactionOut']
export type TransactionPage = components['schemas']['TransactionPage']

export const ACCOUNT_KINDS: AccountKind[] = [
  'current', 'credit_card', 'instant_savings', 'fixed_term', 'savings', 'loan', 'depot', 'other'
]

export function accountKindLabel(t: Translate, kind: AccountKind): string {
  return t(`accountKind.${kind}`)
}

export function accountNote(t: Translate, a: AccountOut): string | null {
  if (!a.balance_available && !a.transactions_available) return t('account.noData')
  // A depot has positions instead of transactions, nothing is missing there.
  if (!a.transactions_available && a.kind !== 'depot') return t('account.balanceOnly')
  if (!a.balance_available) return t('account.noBalance')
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

// Accounts by kind with one exact sum per currency; accounts without a balance are only counted.
export function groupAccounts(accounts: AccountOut[]) {
  return ACCOUNT_KINDS.map((kind) => {
    const members = accounts.filter(a => a.kind === kind)
    const known = members.filter(a => a.balance !== null)
    const sums = [...new Set(known.map(a => a.currency))].map(currency => ({
      currency, total: sumMoney(known.filter(a => a.currency === currency).map(a => a.balance!))
    }))
    return { kind, accounts: members, sums, missing: members.length - known.length }
  }).filter(group => group.accounts.length)
}
