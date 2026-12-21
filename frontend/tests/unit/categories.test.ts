import { describe, expect, it } from 'vitest'
import de from '../../i18n/locales/de.json'
import en from '../../i18n/locales/en.json'
import { categoryItems, categoryName, sortCategories, type CategoryOut } from '~/utils/categories'
import type { Translate } from '~/utils/i18n'
import { clampOffset } from '~/utils/paging'

const t: Translate = k => k

const cat = (id: number, kind: CategoryOut['kind'], name: string | null, key: string | null = null): CategoryOut =>
  ({ id, kind, name, key })

const list = [
  cat(1, 'income', null, 'salary'),
  cat(2, 'expense', 'Zoo'),
  cat(3, 'expense', 'Äpfel'),
  cat(4, 'transfer', null, 'savings')
]

describe('categoryName', () => {
  it('prefers the own name', () => expect(categoryName(t, cat(1, 'expense', 'Mine', 'housing'))).toBe('Mine'))
  it('translates a built-in', () => expect(categoryName(t, cat(1, 'expense', null, 'housing'))).toBe('category.housing'))
})

describe('sortCategories', () => {
  it('sorts by kind, then by name in the language', () =>
    expect(sortCategories(t, list, 'de').map(c => c.id)).toEqual([3, 2, 1, 4]))
})

describe('categoryItems', () => {
  it('puts the extra options first and labels each kind', () => {
    const groups = categoryItems(t, list, 'de', [{ label: 'none', value: 'none' }])
    expect(groups.map(g => g.map(i => i.label))).toEqual([
      ['none'],
      ['categoryKind.expense', 'Äpfel', 'Zoo'],
      ['categoryKind.income', 'category.salary'],
      ['categoryKind.transfer', 'category.savings']
    ])
  })
  it('leaves out empty groups', () => expect(categoryItems(t, [list[0]!], 'de')).toHaveLength(1))
})

describe('built-in names', () => {
  // The keys migration 0003 seeds.
  const keys = [
    'housing', 'utilities', 'groceries', 'dining', 'household', 'mobility', 'travel', 'shopping', 'health',
    'insurance', 'telecom', 'entertainment', 'education', 'children', 'gifts', 'fees', 'taxes', 'cash',
    'other_expense', 'salary', 'benefits', 'capital_income', 'other_income', 'transfer', 'card_settlement',
    'savings'
  ]
  it('exist in both languages', () => {
    for (const messages of [de, en]) expect(Object.keys(messages.category).sort()).toEqual([...keys].sort())
  })
})

describe('clampOffset', () => {
  it('keeps a page that still has rows', () => expect(clampOffset(50, 51, 50)).toBe(50))
  it('goes back to the last page', () => expect(clampOffset(100, 100, 50)).toBe(50))
  it('goes to the start when nothing is left', () => expect(clampOffset(50, 0, 50)).toBe(0))
})
