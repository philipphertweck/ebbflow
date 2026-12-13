import { describe, expect, it } from 'vitest'
import { formatBalanceDate, formatMoney } from '~/utils/money'

describe('formatMoney', () => {
  it('formats negative euros', () => {
    const s = formatMoney('-23.40', 'EUR')
    expect(s).toContain('-23,40')
    expect(s).toContain('€')
  })
  it('uses de-DE thousands separators', () => {
    expect(formatMoney('1234.56', 'EUR')).toContain('1.234,56')
  })
})

describe('formatBalanceDate', () => {
  it('formats an ISO date as de-DE', () => {
    expect(formatBalanceDate('2026-12-13')).toBe('13.12.2026')
  })
  it('handles a datetime', () => {
    expect(formatBalanceDate('2026-12-13T10:00:00Z')).toMatch(/^1[23]\.12\.2026$/)
  })
})
