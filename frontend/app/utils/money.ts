// Display only: the decimal string is converted to a Number for formatting, never for arithmetic.
export function formatMoney(amount: string, currency: string): string {
  return new Intl.NumberFormat('de-DE', { style: 'currency', currency }).format(Number(amount))
}

// "2026-12-13" -> "13.12.2026". Date part only, so no timezone shift.
export function formatBalanceDate(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split('-')
  return `${d}.${m}.${y}`
}
