import { describe, expect, it } from 'vitest'
import type { AccountKind, AccountOut } from '~/utils/accounts'
import { ACCOUNT_KIND_LABELS, accountNote, accountPatch } from '~/utils/accounts'

const acc = (extra: Partial<AccountOut> = {}): AccountOut => ({
  id: 1,
  connection_id: 1,
  bank_name: 'Girokonto',
  display_name: null,
  name: 'Girokonto',
  kind: 'current',
  kind_set_by_user: false,
  currency: 'EUR',
  balance: '10.00',
  balance_date: '2026-12-13',
  balance_available: true,
  transactions_available: true,
  ...extra
})

describe('ACCOUNT_KIND_LABELS', () => {
  it('labels every kind', () => {
    const kinds: Record<AccountKind, true> = {
      current: true, credit_card: true, instant_savings: true, fixed_term: true,
      savings: true, loan: true, depot: true, other: true
    }
    expect(Object.keys(ACCOUNT_KIND_LABELS).sort()).toEqual(Object.keys(kinds).sort())
    expect(ACCOUNT_KIND_LABELS.fixed_term).toBe('Fixed-term deposit')
  })
})

describe('accountNote', () => {
  it('balance only', () => expect(accountNote(acc({ transactions_available: false }))).toBe('balance only'))
  it('no balance', () => expect(accountNote(acc({ balance_available: false }))).toBe('no balance'))
  it('neither', () =>
    expect(accountNote(acc({ balance_available: false, transactions_available: false }))).toBe('no data'))
  it('none', () => expect(accountNote(acc())).toBeNull())
})

describe('accountPatch', () => {
  it('is empty when nothing changed', () => expect(accountPatch(acc(), '', 'current')).toEqual({}))
  it('name only has no kind key', () => {
    const p = accountPatch(acc(), 'Mine', 'current')
    expect(p).toEqual({ display_name: 'Mine' })
    expect('kind' in p).toBe(false)
  })
  it('kind only', () => expect(accountPatch(acc(), '', 'savings')).toEqual({ kind: 'savings' }))
  it('clearing an existing name sends an empty string', () => {
    expect(accountPatch(acc({ display_name: 'Mine' }), '', 'current')).toEqual({ display_name: '' })
  })
})
