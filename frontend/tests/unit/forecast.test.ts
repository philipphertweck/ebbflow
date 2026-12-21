import { describe, expect, it } from 'vitest'
import type { AccountOut } from '~/utils/accounts'
import {
  contractLink, coveredAccounts, firstNegative, hasCoveredBalance, monthlyTotal, type RecurringItemOut
} from '~/utils/forecast'
import { sumMoney, toCents } from '~/utils/money'

describe('sumMoney', () => {
  it('adds without float errors', () => expect(sumMoney(['0.10', '0.20'])).toBe('0.30'))
  it('keeps the sign, also below one unit', () => {
    expect(sumMoney(['-12.99', '-820.00'])).toBe('-832.99')
    expect(sumMoney(['1.00', '-1.05'])).toBe('-0.05')
  })
  it('is zero without amounts', () => expect(sumMoney([])).toBe('0.00'))
  it('stays exact with 14 digits', () =>
    expect(sumMoney(['999999999999.99', '999999999999.99', '0.01'])).toBe('1999999999999.99'))
  it('reads negative cents', () => expect(toCents('-0.07')).toBe(-7n))
})

const account = (kind: string, currency: string, balance: string | null) =>
  ({ kind, currency, balance }) as AccountOut

describe('covered accounts', () => {
  const accounts = [
    account('current', 'EUR', null), account('credit_card', 'EUR', '1.00'),
    account('instant_savings', 'EUR', '5.00'), account('current', 'CHF', '5.00')
  ]
  it('are current accounts and cards of the currency', () =>
    expect(coveredAccounts(accounts, 'EUR')).toEqual(accounts.slice(0, 2)))
  it('need at least one balance', () => {
    expect(hasCoveredBalance(accounts, 'EUR')).toBe(true)
    expect(hasCoveredBalance([accounts[0]!, accounts[2]!], 'EUR')).toBe(false)
  })
})

describe('firstNegative', () => {
  const points = [{ balance: '5.00' }, { balance: '0.00' }, { balance: '-0.01' }, { balance: '-3.00' }]
  it('finds the first balance below zero; zero is not below', () => expect(firstNegative(points)).toBe(points[2]))
  it('finds nothing otherwise', () => expect(firstNegative(points.slice(0, 2))).toBeUndefined())
})

describe('contracts', () => {
  const item = (direction: 'in' | 'out', monthly_amount: string, dismissed = false) =>
    ({ direction, monthly_amount, dismissed }) as RecurringItemOut
  it('totals one direction without the dismissed ones', () => {
    const items = [item('out', '-10.10'), item('out', '-0.20'), item('out', '-99.00', true), item('in', '2450.00')]
    expect(monthlyTotal(items, 'out')).toBe('-10.30')
    expect(monthlyTotal(items, 'in')).toBe('2450.00')
  })
  it('links to the transactions of the account, with a search the filter accepts', () => {
    expect(contractLink({ account_id: 7, name: 'Demo Streaming' }))
      .toEqual({ path: '/transactions', query: { account: '7', q: 'Demo Streaming' } })
    expect(contractLink({ account_id: 7, name: 'x'.repeat(150) }).query.q).toHaveLength(100)
  })
})
