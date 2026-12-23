import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import de from '../../i18n/locales/de.json'
import {
  addBlock, BLOCK_WIDTHS, DEFAULT_BLOCKS, lowestPoint, moveBlock, payday, perDay, removeBlock, resizeBlock, unusedBlocks,
  type DashboardBlock
} from '~/utils/dashboard'

const schemas = readFileSync(fileURLToPath(new URL('../../../backend/ebbflow/api/schemas.py', import.meta.url)), 'utf8')
const between = (from: string, to: RegExp) => schemas.split(from)[1]!.split(to)[0]!

describe('block catalogue', () => {
  it('has the widths of the backend', () => {
    const rows = [...between('BLOCK_WIDTHS: dict', /\n\}/).matchAll(/"(\w+)": \(([^)]*)\)/g)]
    expect(Object.fromEntries(rows.map(([, type, widths]) => [type, [...widths!.matchAll(/"(\w+)"/g)].map(m => m[1])])))
      .toEqual(BLOCK_WIDTHS)
  })
  it('has the default layout of the backend', () => {
    const rows = [...between('DEFAULT_DASHBOARD = [', /\n\]/).matchAll(/type="(\w+)", width="(\w+)"/g)]
    expect(rows.map(([, type, width]) => ({ type, width }))).toEqual(DEFAULT_BLOCKS)
  })
  it('names and describes every block', () => {
    const types = Object.keys(BLOCK_WIDTHS).sort()
    expect(Object.keys(de.dashboard.block).sort()).toEqual(types)
    expect(Object.keys(de.dashboard.about).sort()).toEqual(types)
  })
})

describe('layout operations', () => {
  const blocks: DashboardBlock[] = [{ type: 'net_worth', width: 's' }, { type: 'spent', width: 's' }, { type: 'goals', width: 'm' }]
  const types = (list: DashboardBlock[]) => list.map(b => b.type)

  it('adds at the end with the default width, else the narrowest, and never twice', () => {
    expect(addBlock(blocks, 'upcoming').at(-1)).toEqual({ type: 'upcoming', width: 'xl' })
    expect(addBlock(blocks, 'recent').at(-1)).toEqual({ type: 'recent', width: 'm' })
    expect(addBlock(blocks, 'spent')).toBe(blocks)
  })
  it('knows the blocks not in use', () => {
    expect(unusedBlocks(blocks)).not.toContain('goals')
    expect(unusedBlocks(blocks)).toHaveLength(15)
    expect(unusedBlocks([])).toHaveLength(18)
  })
  it('removes', () => expect(types(removeBlock(blocks, 'spent'))).toEqual(['net_worth', 'goals']))
  it('moves, and leaves the array alone beyond the ends', () => {
    expect(types(moveBlock(blocks, 2, 0))).toEqual(['goals', 'net_worth', 'spent'])
    expect(types(moveBlock(blocks, 0, 1))).toEqual(['spent', 'net_worth', 'goals'])
    expect(moveBlock(blocks, 0, -1)).toBe(blocks)
    expect(moveBlock(blocks, 2, 3)).toBe(blocks)
    expect(types(blocks)).toEqual(['net_worth', 'spent', 'goals'])
  })
  it('resizes to allowed widths only', () => {
    expect(resizeBlock(blocks, 'spent', 'm')[1]).toEqual({ type: 'spent', width: 'm' })
    expect(resizeBlock(blocks, 'spent', 'full')).toEqual(blocks)
  })
})

describe('per day', () => {
  const due = (date: string, amount: string, account_id = 1, name = amount) => ({ date, amount, account_id, name })
  const covered = new Set([1])
  const run = (balance: string, upcoming: ReturnType<typeof due>[], today = '2026-12-23') =>
    perDay(today, balance, upcoming, covered)

  it('divides what is left after the fixed payments by the days until payday, rounded down', () => {
    const result = run('1000.00', [
      due('2026-12-28', '12.46'), due('2026-12-30', '-100.00'), due('2027-01-01', '2450.00'), due('2027-01-03', '-820.00')
    ])
    // 912.46 for the 9 days from 23.12. to 31.12.
    expect(result).toEqual({ amount: '101.38', missing: null, payday: '2027-01-01', last: '2026-12-31', days: 9 })
  })
  it('has one day when the salary comes tomorrow', () =>
    expect(run('50.00', [due('2026-12-24', '2450.00')])).toMatchObject({ amount: '50.00', days: 1 }))
  it('counts to the end of the month without an expected income', () => {
    expect(run('90.00', [due('2027-01-03', '-820.00')])).toMatchObject({ amount: '10.00', payday: null, last: '2026-12-31', days: 9 })
    expect(run('7.00', [], '2026-12-31')).toMatchObject({ amount: '7.00', days: 1 })
  })
  it('says what is missing', () => {
    expect(run('10.00', [due('2026-12-28', '-30.50')])).toMatchObject({ amount: '0.00', missing: '20.50' })
    expect(run('10.00', [due('2026-12-28', '-10.00')])).toMatchObject({ amount: '0.00', missing: '0.00' })
  })
  it('ignores accounts the forecast does not cover, their income too', () =>
    expect(run('90.00', [due('2026-12-24', '-1000.00', 2), due('2026-12-25', '5000.00', 2)]))
      .toMatchObject({ amount: '10.00', payday: null }))
  it('does not deduct what is due on payday itself', () =>
    expect(run('20.00', [due('2026-12-25', '2450.00'), due('2026-12-25', '-820.00'), due('2026-12-25', '-12.99')]))
      .toMatchObject({ amount: '10.00', days: 2 }))
  it('takes the next date of the largest income, never today', () => {
    expect(payday([due('2026-12-28', '12.46'), due('2027-01-01', '2450.00')], '2026-12-23')).toBe('2027-01-01')
    expect(payday([due('2026-12-23', '2450.00'), due('2026-12-28', '12.46')], '2026-12-23')).toBeNull()
    expect(payday([due('2026-12-23', '500.00', 1, 'pay'), due('2026-12-30', '500.00', 1, 'pay')], '2026-12-23')).toBe('2026-12-30')
  })
  it('finds the first of the lowest points', () => {
    const points = [{ date: 'a', balance: '5.00' }, { date: 'b', balance: '-1.00' }, { date: 'c', balance: '-1.00' }]
    expect(lowestPoint(points)).toBe(points[1])
    expect(lowestPoint([])).toBeUndefined()
  })
})
