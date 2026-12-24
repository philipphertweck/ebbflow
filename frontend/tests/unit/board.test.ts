import { describe, expect, it } from 'vitest'
import type { AccountOut } from '~/utils/accounts'
import { boardRows, formatDayMonth, signalRow } from '~/utils/board'
import type { ForecastOut } from '~/utils/forecast'

const rows = (...amounts: string[]) => amounts.map(amount => ({ amount }))

describe('signalRow', () => {
  it('marks the largest money coming in, not the first', () => {
    expect(signalRow(rows('-820.00', '12.46', '2450.00', '100.00'))).toBe(2)
    expect(signalRow(rows('5.00', '5.00'))).toBe(0)
  })
  it('marks nothing without one', () => {
    expect(signalRow(rows('-0.01', '0.00'))).toBe(-1)
    expect(signalRow([])).toBe(-1)
  })
})

describe('formatDayMonth', () => {
  it('writes day and month', () => {
    expect(formatDayMonth('2026-12-28', 'de')).toBe('28.12.')
    expect(formatDayMonth('2026-12-28', 'en')).toBe('28/12')
  })
})

describe('boardRows', () => {
  const account = (id: number, kind: string, balance: string | null) =>
    ({ id, name: `A${id}`, kind, currency: 'EUR', balance }) as AccountOut
  const accounts = [account(1, 'current', '100.00'), account(2, 'savings', '5.00')]
  const due = (date: string, account_id = 1) => ({ date, name: 'x', amount: '-1.00', account_id })
  const forecast = (upcoming: ReturnType<typeof due>[]) => ({
    currency: 'EUR',
    points: [{ date: '2026-12-23', balance: '100.00' }, { date: '2026-12-24', balance: '90.00' }, { date: '2026-12-28', balance: '80.00' }],
    upcoming
  }) as ForecastOut
  const after = (upcoming: ReturnType<typeof due>[], list = accounts) => boardRows(forecast(upcoming), list).map(r => r.after)

  it('gives the balance of the day to its last payment only', () =>
    expect(after([due('2026-12-24'), due('2026-12-28'), due('2026-12-28')])).toEqual(['90.00', null, '80.00']))
  it('counts what is still due today with tomorrow', () => {
    expect(after([due('2026-12-23')])).toEqual(['90.00'])
    expect(after([due('2026-12-23'), due('2026-12-24')])).toEqual([null, '90.00'])
  })
  it('has no balance for accounts the forecast does not cover, nor without any balance', () => {
    expect(after([due('2026-12-28', 2)])).toEqual([null])
    expect(after([due('2026-12-28')], [account(1, 'current', null)])).toEqual([null])
  })
  it('names the account', () => expect(boardRows(forecast([due('2026-12-28')]), accounts)[0]!.account).toBe('A1'))
})
