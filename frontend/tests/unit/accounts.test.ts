import { describe, expect, it } from 'vitest'
import type { AccountKind, AccountOut } from '~/utils/accounts'
import { ACCOUNT_KINDS, accountKindLabel, accountNote, accountPatch, groupAccounts } from '~/utils/accounts'
import type { Translate } from '~/utils/i18n'

const t: Translate = (k, n) => n ? `${k} ${JSON.stringify(n)}` : k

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

describe('account kinds', () => {
  it('lists every kind', () => {
    const kinds: Record<AccountKind, true> = {
      current: true, credit_card: true, instant_savings: true, fixed_term: true,
      savings: true, loan: true, depot: true, other: true
    }
    expect([...ACCOUNT_KINDS].sort()).toEqual(Object.keys(kinds).sort())
    expect(ACCOUNT_KINDS.length).toBe(8)
  })
  it('labels by key', () => expect(accountKindLabel(t, 'fixed_term')).toBe('accountKind.fixed_term'))
})

describe('accountNote', () => {
  it('balance only', () => expect(accountNote(t, acc({ transactions_available: false }))).toBe('account.balanceOnly'))
  it('no balance', () => expect(accountNote(t, acc({ balance_available: false }))).toBe('account.noBalance'))
  it('neither', () =>
    expect(accountNote(t, acc({ balance_available: false, transactions_available: false }))).toBe('account.noData'))
  it('none', () => expect(accountNote(t, acc())).toBeNull())
  it('a depot without transactions lacks nothing', () =>
    expect(accountNote(t, acc({ kind: 'depot', transactions_available: false }))).toBeNull())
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

describe('grouping by kind', () => {
  it('sums exactly per currency and counts what has no balance', () => {
    const groups = groupAccounts([
      acc({ id: 1, kind: 'savings', balance: '0.10' }),
      acc({ id: 2, kind: 'current', balance: null }),
      acc({ id: 3, kind: 'savings', balance: '0.20' }),
      acc({ id: 4, kind: 'savings', balance: '-5.00', currency: 'CHF' }),
      acc({ id: 5, kind: 'savings', balance: null })
    ])
    expect(groups.map(g => [g.kind, g.accounts.map(a => a.id), g.sums, g.missing])).toEqual([
      ['current', [2], [], 1],
      ['savings', [1, 3, 4, 5], [{ currency: 'EUR', total: '0.30' }, { currency: 'CHF', total: '-5.00' }], 1]
    ])
  })
})
