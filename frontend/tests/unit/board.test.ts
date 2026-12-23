import { describe, expect, it } from 'vitest'
import { formatDayMonth, signalRow } from '~/utils/board'

const rows = (...amounts: string[]) => amounts.map(amount => ({ amount }))

describe('signalRow', () => {
  it('marks the first money coming in', () => expect(signalRow(rows('-820.00', '12.46', '2450.00'))).toBe(1))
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
