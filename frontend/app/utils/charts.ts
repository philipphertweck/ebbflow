// Geometry for the hand-made charts. Money arrives as strings and becomes a Number only here.
// Coordinates are percentages (0..100), so the charts scale without measuring.

// Round tick values that enclose min..max; the first and last one are the axis domain.
export function niceTicks(min: number, max: number, count = 4): number[] {
  const span = max - min || Math.abs(max) || 1
  const raw = span / count
  const magnitude = 10 ** Math.floor(Math.log10(raw))
  // Never finer than one unit of money: the axis shows no cents.
  const step = Math.max(1, magnitude * [1, 2, 2.5, 5, 10].find(f => f * magnitude >= raw)!)
  const first = Math.floor(min / step)
  const last = Math.max(Math.ceil(max / step), first + 1)
  return Array.from({ length: last - first + 1 }, (_, i) => (first + i) * step)
}

export const xPercent = (index: number, count: number) => count > 1 ? (index / (count - 1)) * 100 : 50

// Distance from the top of the plot.
export const yPercent = (value: number, low: number, high: number) => ((high - value) / (high - low)) * 100

// `from` and `count` place a part of a longer curve.
export function linePath(values: number[], low: number, high: number, from = 0, count = values.length): string {
  // A single value is drawn as a flat line across the plot.
  const flat = count === 1
  const points = flat ? [values[0]!, values[0]!] : values
  return points
    .map((v, i) => `${i ? 'L' : 'M'}${round(xPercent(from + i, flat ? 2 : count))} ${round(yPercent(v, low, high))}`)
    .join(' ')
}

export function areaPath(values: number[], low: number, high: number): string {
  if (!values.length) return ''
  const base = round(yPercent(Math.min(Math.max(0, low), high), low, high))
  return `${linePath(values, low, high)} L100 ${base} L0 ${base} Z`
}

const round = (n: number) => Math.round(n * 100) / 100

// Index of the point nearest to a position given as a fraction of the plot width.
export function nearestIndex(fraction: number, count: number): number {
  return Math.min(count - 1, Math.max(0, Math.round(fraction * (count - 1))))
}

// Indexes of month starts, thinned out to at most `max` labels.
export function monthTicks(dates: string[], max: number): number[] {
  const starts = dates.flatMap((d, i) => d.endsWith('-01') ? [i] : [])
  const every = Math.ceil(starts.length / max)
  return starts.filter((_, i) => i % every === 0)
}

// The last point of every month, as the text alternative of the curve.
export function monthEnds<T extends { date: string }>(points: T[]): T[] {
  return points.filter((p, i) => p.date.slice(0, 7) !== points[i + 1]?.date.slice(0, 7))
}

// Bar length; refunds can make a value negative, which draws no bar.
export const barPercent = (value: number, max: number) => max > 0 ? (Math.max(0, value) / max) * 100 : 0

// Share of the positive totals; null for rows that are not part of them.
export function shares(totals: number[]): (number | null)[] {
  const sum = totals.reduce((s, v) => s + Math.max(0, v), 0)
  return totals.map(v => v > 0 ? v / sum : null)
}

// The stored values of a depot from the first stored day on. Empty unless there are two different
// stored days: the first is `from`, the last the day of the last sync.
export function depotCurve<T extends { date: string }>(points: T[], from: string | null, syncedAt: string): T[] {
  // shortcut: the sync day in UTC, as the backend dates its snapshots; a server far from UTC can
  // hide a two-day curve, until the API names the stored days.
  if (!from || from >= new Date(syncedAt).toISOString().slice(0, 10)) return []
  return points.filter(p => p.date >= from)
}
