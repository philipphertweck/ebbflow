import { intlLocale } from '~/utils/i18n'

// Display only: the decimal string is converted to a Number for formatting, never for arithmetic.
export function formatMoney(amount: string, currency: string, locale: string): string {
  return new Intl.NumberFormat(intlLocale(locale), { style: 'currency', currency }).format(Number(amount))
}

// "2026-12-13" -> "13.12.2026" (de) / "13/12/2026" (en). Date part only, so no timezone shift.
export function formatBalanceDate(iso: string, locale: string): string {
  const [y, m, d] = iso.slice(0, 10).split('-')
  return locale === 'en' ? `${d}/${m}/${y}` : `${d}.${m}.${y}`
}

// Short form for axis labels, e.g. "€2.5K".
export function formatAxis(value: number, currency: string, locale: string): string {
  return new Intl.NumberFormat(intlLocale(locale), {
    style: 'currency', currency, notation: 'compact', minimumFractionDigits: 0, maximumFractionDigits: 1
  }).format(value)
}

// Sums in integer cents (BigInt), so that no float ever touches money.
export function toCents(amount: string): bigint {
  const [units, cents = ''] = amount.split('.')
  return BigInt(units + cents.padEnd(2, '0'))
}

export function sumMoney(amounts: string[]): string {
  const total = amounts.reduce((sum, a) => sum + toCents(a), 0n)
  const digits = String(total < 0n ? -total : total).padStart(3, '0')
  return `${total < 0n ? '-' : ''}${digits.slice(0, -2)}.${digits.slice(-2)}`
}
