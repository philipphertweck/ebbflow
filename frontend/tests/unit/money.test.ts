import { describe, expect, it } from 'vitest'
import { formatBalanceDate, formatMoney } from '~/utils/money'

// Intl uses a no-break space before the currency sign in German
const nb = (s: string) => s.replace(/\u00a0/g, ' ')

describe('formatMoney', () => {
  it('formats euros in German', () => expect(nb(formatMoney('1234.56', 'EUR', 'de'))).toBe('1.234,56 €'))
  it('formats euros in English', () => expect(formatMoney('1234.56', 'EUR', 'en')).toBe('€1,234.56'))
  it('keeps the minus in both', () => {
    expect(nb(formatMoney('-23.40', 'EUR', 'de'))).toBe('-23,40 €')
    expect(formatMoney('-23.40', 'EUR', 'en')).toBe('-€23.40')
  })
})

describe('formatBalanceDate', () => {
  it('formats dates per locale', () => {
    expect(formatBalanceDate('2026-12-13', 'de')).toBe('13.12.2026')
    expect(formatBalanceDate('2026-12-13T00:00:00Z', 'en')).toBe('13/12/2026')
  })
})
