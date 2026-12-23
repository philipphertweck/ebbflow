// Relative and dependency-free: the browser tests import this file too.
import type { components } from '../types/api'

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
  uncategorized: ['s', 'm']
}

export const DEFAULT_BLOCKS: DashboardBlock[] = [
  { type: 'month_end', width: 'l' },
  { type: 'net_worth', width: 's' },
  { type: 'spent', width: 's' },
  { type: 'upcoming', width: 'xl' },
  { type: 'categories', width: 'm' },
  { type: 'subscriptions', width: 's' },
  { type: 'insurances', width: 's' },
  { type: 'depot', width: 's' },
  { type: 'goals', width: 's' },
  { type: 'budgets', width: 'l' },
  { type: 'balance_history', width: 'l' }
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
