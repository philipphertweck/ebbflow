import { intlLocale } from './i18n' // relative: the browser tests load this file through dashboard.ts

// Intl writes a hyphen; amounts shown as text get the real minus sign. Never for input fields or the API.
const minus = (text: string) => text.replace('-', '−')

// Display only: the decimal string is converted to a Number for formatting, never for arithmetic.
export function formatMoney(amount: string, currency: string, locale: string): string {
  return minus(new Intl.NumberFormat(intlLocale(locale), { style: 'currency', currency }).format(Number(amount)))
}

// "2026-12-13" -> "13.12.2026" (de) / "13/12/2026" (en). Date part only, so no timezone shift.
export function formatBalanceDate(iso: string, locale: string): string {
  const [y, m, d] = iso.slice(0, 10).split('-')
  return locale === 'en' ? `${d}/${m}/${y}` : `${d}.${m}.${y}`
}

// A decimal string as the value of an amount field, e.g. "1.500,00" (de); parseBalance reads it back.
export function formatAmountInput(amount: string, locale: string): string {
  return format(amount, locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

// Axis labels: whole amounts with thousands separators, e.g. "€6,000".
export function formatAxis(value: number, currency: string, locale: string): string {
  return minus(new Intl.NumberFormat(intlLocale(locale), {
    style: 'currency', currency, minimumFractionDigits: 0, maximumFractionDigits: 1
  }).format(value))
}

// Sums in integer cents (BigInt), so that no float ever touches money.
export function toCents(amount: string): bigint {
  const [units, cents = ''] = amount.split('.')
  return BigInt(units + cents.padEnd(2, '0'))
}

export const negate = (amount: string) =>
  amount.startsWith('-') ? amount.slice(1) : toCents(amount) === 0n ? amount : `-${amount}`

export function fromCents(cents: bigint): string {
  const digits = String(cents < 0n ? -cents : cents).padStart(3, '0')
  return `${cents < 0n ? '-' : ''}${digits.slice(0, -2)}.${digits.slice(-2)}`
}

export function sumMoney(amounts: string[]): string {
  return fromCents(amounts.reduce((sum, a) => sum + toCents(a), 0n))
}

// The strings go to Intl as they are: it formats decimal strings exactly, a Number would round them.
const format = (value: string, locale: string, options: Intl.NumberFormatOptions) =>
  new Intl.NumberFormat(intlLocale(locale), options).format(value as `${number}`)

export function formatQuantity(quantity: string, locale: string): string {
  return format(quantity, locale, { maximumFractionDigits: 8 })
}

export function formatPrice(price: string, currency: string, locale: string): string {
  return format(price, locale, { style: 'currency', currency, minimumFractionDigits: 2, maximumFractionDigits: 6 })
}

// Always signed, so that gain and loss read without colour.
export function formatGain(amount: string, currency: string, locale: string): string {
  return minus(format(amount, locale, { style: 'currency', currency, signDisplay: 'exceptZero' }))
}

// The backend sends percent (18.32), which the unit style takes as it is.
export function formatPercent(percent: string, locale: string): string {
  return minus(format(percent, locale, {
    style: 'unit', unit: 'percent', signDisplay: 'exceptZero', minimumFractionDigits: 2, maximumFractionDigits: 2
  }))
}

// Fixed time zone: server and browser render the same text.
export function formatDateTime(iso: string, locale: string): string {
  return new Intl.DateTimeFormat(intlLocale(locale), {
    dateStyle: 'medium', timeStyle: 'short', timeZone: 'Europe/Berlin'
  }).format(new Date(iso))
}
