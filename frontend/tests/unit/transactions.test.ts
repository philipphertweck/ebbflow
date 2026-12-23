import { describe, expect, it } from 'vitest'
import {
  dayHeading, groupByDay, parsePart, sameParts, splitParts, splitRemainder, splitRow, transactionPatch
} from '~/utils/transactions'

const rows = (...amounts: string[]) => amounts.map(amount => ({ category: 'none', amount }))

describe('split amounts', () => {
  it('reads German and English input, positive only', () => {
    expect(parsePart('1.234,56 €')).toBe('1234.56')
    expect(parsePart('1,234.56')).toBe('1234.56')
    expect(parsePart('0,5')).toBe('0.5')
    for (const bad of ['', '0', '0,00', '-5', '1,234,5', 'abc', '1.2345']) expect(parsePart(bad)).toBeNull()
  })

  it('computes the remainder exactly', () => {
    expect(splitRemainder('-0.30', rows('0,1', '0,2'))).toBe('0.00')
    expect(splitRemainder('-10.00', rows('3', ''))).toBe('7.00')
    expect(splitRemainder('10.00', rows('12', ''))).toBe('-2.00')
    expect(splitRemainder('-999999999999.99', rows('999999999999,98'))).toBe('0.01')
  })

  it('applies the sign of the transaction', () => {
    expect(splitParts('-10.00', [{ category: '3', amount: '7,50' }, { category: 'none', amount: '2.5' }]))
      .toEqual([{ category_id: 3, amount: '-7.50' }, { category_id: null, amount: '-2.5' }])
    expect(splitParts('10.00', rows('4', '6'))!.map(p => p.amount)).toEqual(['4', '6'])
  })

  it('refuses a rest, a bad row and too few or too many parts', () => {
    expect(splitParts('-10.00', rows('4', '5'))).toBeNull()
    expect(splitParts('-10.00', rows('10', ''))).toBeNull()
    expect(splitParts('-10.00', rows('10'))).toBeNull()
    expect(splitParts('-20.00', rows(...Array<string>(20).fill('1')))).toHaveLength(20)
    expect(splitParts('-21.00', rows(...Array<string>(21).fill('1')))).toBeNull()
  })

  it('shows saved parts unsigned and in the language\'s decimal mark', () => {
    expect(splitRow({ category_id: null, amount: '-12.50' }, 'de')).toEqual({ category: 'none', amount: '12,50' })
    expect(splitRow({ category_id: 4, amount: '12.50' }, 'en')).toEqual({ category: '4', amount: '12.50' })
  })

  it('knows unchanged parts', () => {
    const a = [{ category_id: 1, amount: '-1.50' }]
    expect(sameParts(a, [{ category_id: 1, amount: '-1.5' }])).toBe(true)
    expect(sameParts(a, [{ category_id: 2, amount: '-1.50' }])).toBe(false)
    expect(sameParts(a, [])).toBe(false)
  })
})

describe('note and tags', () => {
  const saved = { note: null, tags: ['a'] }
  it('sends only what changed', () => {
    expect(transactionPatch(saved, '  ', ['a'])).toEqual({})
    expect(transactionPatch(saved, ' hi ', ['a'])).toEqual({ note: 'hi' })
    expect(transactionPatch(saved, '', ['a', ' b ', ' '])).toEqual({ tags: ['a', 'b'] })
    expect(transactionPatch({ note: 'x', tags: [] }, '', [])).toEqual({ note: '' })
  })
})

describe('day grouping', () => {
  const t = (key: string) => key
  const on = (...dates: string[]) => dates.map((booking_date, id) => ({ id, booking_date }))

  it('groups consecutive days and keeps the order', () => {
    const days = groupByDay(on('2026-12-23', '2026-12-23', '2026-12-20', '2025-12-31'))
    expect(days.map(d => [d.date, d.items.map(i => i.id)]))
      .toEqual([['2026-12-23', [0, 1]], ['2026-12-20', [2]], ['2025-12-31', [3]]])
    expect(groupByDay([])).toEqual([])
  })

  it('names today and yesterday, else weekday and date, with the year only for another one', () => {
    expect(dayHeading(t, '2026-12-23', '2026-12-23', 'de')).toBe('transactions.today')
    expect(dayHeading(t, '2025-12-31', '2026-01-01', 'de')).toBe('transactions.yesterday')
    expect(dayHeading(t, '2026-12-22', '2026-12-24', 'de')).toBe('Dienstag, 22. Dezember')
    expect(dayHeading(t, '2025-12-22', '2026-12-23', 'de')).toBe('Montag, 22. Dezember 2025')
    expect(dayHeading(t, '2026-12-22', '2026-12-24', 'en')).toBe('Tuesday 22 December')
  })
})
