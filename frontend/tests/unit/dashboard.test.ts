import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import de from '../../i18n/locales/de.json'
import {
  addBlock, BLOCK_WIDTHS, DEFAULT_BLOCKS, moveBlock, removeBlock, resizeBlock, unusedBlocks, type DashboardBlock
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
    expect(unusedBlocks(blocks)).toHaveLength(13)
    expect(unusedBlocks([])).toHaveLength(16)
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
