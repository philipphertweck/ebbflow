// Relative and dependency-free: the browser tests import this file too.
import type { components } from '../types/api'
import { fromCents, toCents } from './money'

export type DashboardBlock = components['schemas']['DashboardBlock']
export type DashboardOut = components['schemas']['DashboardOut']
export type BlockType = DashboardBlock['type']
export type BlockWidth = DashboardBlock['width']
// What every block component gets; `month` is unset while there is none.
export type BlockProps = { type: BlockType, width: BlockWidth, month?: string, currency: string }

// Copies of BLOCK_WIDTHS and DEFAULT_DASHBOARD (backend/ebbflow/api/schemas.py): the OpenAPI
// schema does not carry them. tests/unit/dashboard.test.ts notices drift.
export const BLOCK_WIDTHS: Record<BlockType, BlockWidth[]> = {
  month_end: ['m', 'l'],
  net_worth: ['s', 'm'],
  spent: ['s', 'm'],
  upcoming: ['m', 'l', 'xl', 'full'],
  categories: ['m', 'l'],
  balance_history: ['l', 'xl', 'full'],
  months: ['l', 'xl', 'full'],
  budgets: ['m', 'l'],
  goals: ['s', 'm'],
  subscriptions: ['s', 'm'],
  insurances: ['s', 'm'],
  contracts: ['s', 'm'],
  depot: ['s', 'm'],
  capital_income: ['s', 'm'],
  recent: ['m', 'l'],
  uncategorized: ['s', 'm'],
  per_day: ['s', 'm'],
  balance_ahead: ['l', 'xl', 'full']
}

export const DEFAULT_BLOCKS: DashboardBlock[] = [
  { type: 'month_end', width: 'l' },
  { type: 'per_day', width: 's' },
  { type: 'net_worth', width: 's' },
  { type: 'upcoming', width: 'xl' },
  { type: 'categories', width: 'm' },
  { type: 'subscriptions', width: 's' },
  { type: 'insurances', width: 's' },
  { type: 'depot', width: 's' },
  { type: 'goals', width: 's' },
  { type: 'budgets', width: 'm' },
  { type: 'balance_ahead', width: 'xl' },
  { type: 'balance_history', width: 'full' }
]

export const unusedBlocks = (blocks: DashboardBlock[]) =>
  (Object.keys(BLOCK_WIDTHS) as BlockType[]).filter(type => !blocks.some(b => b.type === type))

// Appended with the width of the default layout, else the narrowest one.
export function addBlock(blocks: DashboardBlock[], type: BlockType): DashboardBlock[] {
  if (blocks.some(b => b.type === type)) return blocks
  const width = DEFAULT_BLOCKS.find(b => b.type === type)?.width ?? BLOCK_WIDTHS[type][0]!
  return [...blocks, { type, width }]
}

export const removeBlock = (blocks: DashboardBlock[], type: BlockType) => blocks.filter(b => b.type !== type)

// Returns the same array when nothing moves.
export function moveBlock(blocks: DashboardBlock[], from: number, to: number): DashboardBlock[] {
  if (from === to || !blocks[from] || to < 0 || to >= blocks.length) return blocks
  const next = [...blocks]
  next.splice(to, 0, ...next.splice(from, 1))
  return next
}

export const resizeBlock = (blocks: DashboardBlock[], type: BlockType, width: BlockWidth) =>
  blocks.map(b => b.type === type && BLOCK_WIDTHS[type].includes(width) ? { type, width } : b)

type Upcoming = components['schemas']['UpcomingOut']
type Point = components['schemas']['BalancePointOut']

// The next date of the largest expected income; null when none is known after today.
export function payday(upcoming: Upcoming[], today: string): string | null {
  let largest: Upcoming | undefined
  for (const u of upcoming) {
    if (toCents(u.amount) > (largest ? toCents(largest.amount) : 0n)) largest = u
  }
  return upcoming.find(u => u.date > today && u.name === largest?.name && u.account_id === largest.account_id
    && u.amount === largest.amount)?.date ?? null
}

const lastOfMonth = (iso: string) => {
  const [y, m] = iso.split('-').map(Number) as [number, number]
  return `${iso.slice(0, 7)}-${new Date(Date.UTC(y, m, 0)).getUTCDate()}`
}

// The days the money has to last: today up to the day before payday, else up to the end of the month.
export function period(upcoming: Upcoming[], today: string) {
  const day = payday(upcoming, today)
  const last = day
    ? new Date(Date.parse(day) - 86_400_000).toISOString().slice(0, 10)
    : lastOfMonth(today)
  return { payday: day, last, days: Math.round((Date.parse(last) - Date.parse(today)) / 86_400_000) + 1 }
}

// What can be spent per day: the balance and the fixed payments of the covered accounts until then,
// without everyday spending, rounded down to the cent. `missing` is set when nothing is left.
export function perDay(today: string, balance: string, upcoming: Upcoming[], covered: Set<number>) {
  const own = upcoming.filter(u => covered.has(u.account_id))
  const { payday, last, days } = period(own, today)
  const free = own.filter(u => u.date <= last).reduce((sum, u) => sum + toCents(u.amount), toCents(balance))
  return {
    amount: fromCents(free > 0n ? free / BigInt(days) : 0n),
    missing: free > 0n ? null : fromCents(-free),
    payday,
    last,
    days
  }
}

// The first of the lowest balances.
export function lowestPoint(points: Point[]): Point | undefined {
  return points.reduce<Point | undefined>((low, p) => !low || toCents(p.balance) < toCents(low.balance) ? p : low, undefined)
}
