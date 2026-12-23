import { describe, expect, it } from 'vitest'
import {
  areaPath, barPercent, depotCurve, linePath, monthEnds, monthTicks, nearestIndex, niceTicks, shares, xPercent
} from '~/utils/charts'
import { formatAxis } from '~/utils/money'
import { formatMonth, monthRange } from '~/utils/months'

describe('niceTicks', () => {
  it('encloses the values with round steps', () =>
    expect(niceTicks(0, 8700)).toEqual([0, 2500, 5000, 7500, 10000]))
  it('covers negative values', () => expect(niceTicks(-300, 900)).toEqual([-500, 0, 500, 1000]))
  it('gives a domain for all-zero data', () => expect(niceTicks(0, 0)).toEqual([0, 1]))
  it('gives a domain for a single value', () => expect(niceTicks(50, 50)).toEqual([40, 60]))
})

describe('paths', () => {
  it('draws from left to right, high values on top', () =>
    expect(linePath([0, 10, 5], 0, 10)).toBe('M0 100 L50 0 L100 50'))
  it('draws a single point as a flat line', () => expect(linePath([5], 0, 10)).toBe('M0 50 L100 50'))
  it('closes the area at zero, also with negative values', () =>
    expect(areaPath([-10, 10], -10, 10)).toBe('M0 100 L100 0 L100 50 L0 50 Z'))
  it('is empty without values', () => expect(areaPath([], 0, 1)).toBe(''))
})

describe('positions', () => {
  it('centres a single point', () => expect(xPercent(0, 1)).toBe(50))
  it('snaps to the nearest point inside the plot', () => {
    expect([-1, 0.4, 0.6, 2].map(f => nearestIndex(f, 3))).toEqual([0, 1, 1, 2])
  })
  it('thins out the month labels', () => {
    const dates = ['2026-01-01', '2026-01-02', '2026-02-01', '2026-03-01', '2026-04-01']
    expect(monthTicks(dates, 2)).toEqual([0, 3])
    expect(monthTicks(['2026-01-02'], 2)).toEqual([])
  })
  it('keeps the last point of each month', () =>
    expect(monthEnds([{ date: '2026-01-30' }, { date: '2026-01-31' }, { date: '2026-02-01' }]))
      .toEqual([{ date: '2026-01-31' }, { date: '2026-02-01' }]))
})

describe('bars', () => {
  it('clamps refunds and empty data to no bar', () => {
    expect(barPercent(-5, 10)).toBe(0)
    expect(barPercent(0, 0)).toBe(0)
    expect(barPercent(5, 10)).toBe(50)
  })
  it('computes shares from positive totals only', () =>
    expect(shares([75, 25, -40, 0])).toEqual([0.75, 0.25, null, null]))
})

describe('months', () => {
  it('knows the last day, also in February', () => {
    expect(monthRange('2026-02')).toEqual({ from: '2026-02-01', to: '2026-02-28' })
    expect(monthRange('2028-02').to).toBe('2028-02-29')
    expect(monthRange('2026-12').to).toBe('2026-12-31')
  })
  it('formats month names', () => {
    expect(formatMonth('2026-11', 'de', 'long')).toBe('November 2026')
    expect(formatMonth('2026-03-15', 'en', 'long', false)).toBe('March')
  })
  it('formats axis amounts with thousands separators', () => {
    expect(formatAxis(6000, 'EUR', 'en')).toBe('€6,000')
    expect(formatAxis(6000, 'EUR', 'de').replace(/\s/g, ' ')).toBe('6.000 €')
    expect(formatAxis(-2.5, 'EUR', 'en')).toBe('−€2.5')
  })
})

describe('depotCurve', () => {
  const points = ['2026-12-19', '2026-12-20', '2026-12-21', '2026-12-22'].map(date => ({ date }))
  const dates = (from: string | null, syncedAt: string) => depotCurve(points, from, syncedAt).map(p => p.date)

  it('starts at the first stored day', () => expect(dates('2026-12-21', '2026-12-22T10:00:00Z'))
    .toEqual(['2026-12-21', '2026-12-22']))
  it('keeps a curve that was last synced a while ago', () => expect(dates('2026-12-19', '2026-12-20T10:00:00Z'))
    .toHaveLength(4))
  it('invents nothing from a single stored day', () => {
    expect(dates('2026-12-22', '2026-12-22T10:00:00Z')).toEqual([])
    expect(dates('2026-12-20', '2026-12-20T10:00:00Z')).toEqual([])
    expect(dates('2026-12-20', '2026-12-21T00:30:00+01:00')).toEqual([])
    expect(dates(null, '2026-12-22T10:00:00Z')).toEqual([])
  })
})

describe('a part of a curve', () => {
  it('sits where it belongs in the whole', () => {
    expect(linePath([0, 10], 0, 10, 2, 5)).toBe('M50 100 L75 0')
    expect(linePath([5], 0, 10, 0, 1)).toBe('M0 50 L100 50')
  })
})
