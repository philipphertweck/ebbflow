import { describe, expect, it } from 'vitest'
import { formatBalanceDate, formatDateTime, formatGain, formatMoney, formatPercent, formatPrice, formatQuantity, negate } from '~/utils/money'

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

describe('depot numbers', () => {
  it('formats quantities with up to 8 decimals and no trailing zeros', () => {
    expect(formatQuantity('42.50000000', 'de')).toBe('42,5')
    expect(formatQuantity('30.00000000', 'en')).toBe('30')
    expect(formatQuantity('0.00000001', 'en')).toBe('0.00000001')
  })
  it('does not round through a float', () => {
    expect(formatQuantity('123456789012.12345678', 'en')).toBe('123,456,789,012.12345678')
  })
  it('formats prices with 2 to 6 decimals', () => {
    expect(nb(formatPrice('88.200000', 'EUR', 'de'))).toBe('88,20 €')
    expect(formatPrice('0.123456', 'EUR', 'en')).toBe('€0.123456')
  })
  it('signs gains and losses, not zero', () => {
    expect(nb(formatGain('12.30', 'EUR', 'de'))).toBe('+12,30 €')
    expect(formatGain('-349.80', 'EUR', 'en')).toBe('-€349.80')
    expect(formatGain('0.00', 'EUR', 'en')).toBe('€0.00')
  })
  it('takes percent as sent', () => {
    expect(nb(formatPercent('18.32', 'de'))).toBe('+18,32 %')
    expect(formatPercent('-28.10', 'en')).toBe('-28.10%')
  })
  it('shows date and time in German time', () => {
    expect(formatDateTime('2026-12-22T23:30:00Z', 'de')).toContain('23.12.2026')
    expect(formatDateTime('2026-12-22T23:30:00Z', 'de')).toContain('00:30')
  })
})

describe('negate', () => {
  it('turns the sign without a float', () => {
    expect(negate('-12.99')).toBe('12.99')
    expect(negate('999999999999.99')).toBe('-999999999999.99')
    expect(negate('0.00')).toBe('0.00')
  })
})
