import { describe, expect, it } from 'vitest'
import de from '../../i18n/locales/de.json'
import { CATEGORY_HUES, CATEGORY_ICONS, categoryColor, categoryIcon } from '~/utils/categoryColors'

describe('categoryColor', () => {
  it('gives every built-in category one of the eight hues', () => {
    expect(Object.keys(CATEGORY_HUES).sort()).toEqual(Object.keys(de.category).sort())
    for (const hue of Object.values(CATEGORY_HUES)) expect([1, 2, 3, 4, 5, 6, 7, 8]).toContain(hue)
  })
  it('takes built-ins by key, whatever the id', () =>
    expect(categoryColor({ id: 99, key: 'groceries' })).toBe('var(--cat-2)'))
  it('takes own and unknown categories by id', () => {
    expect(categoryColor({ id: 8, key: null })).toBe('var(--cat-1)')
    expect(categoryColor({ id: 15, key: null })).toBe('var(--cat-8)')
    expect(categoryColor({ id: 2, key: 'something_new' })).toBe('var(--cat-3)')
  })
  it('is neutral without a category', () => expect(categoryColor(null)).toBe('var(--cat-none)'))
})

describe('categoryIcon', () => {
  it('gives every built-in category an icon of its own', () => {
    expect(Object.keys(CATEGORY_ICONS).sort()).toEqual(Object.keys(de.category).sort())
    const icons = Object.values(CATEGORY_ICONS)
    expect(new Set(icons).size).toBe(icons.length)
  })
  it('takes built-ins by key, own and unknown ones as a tag, none as a question mark', () => {
    expect(categoryIcon({ key: 'housing' })).toBe('i-lucide-house')
    expect(categoryIcon({ key: null })).toBe('i-lucide-tag')
    expect(categoryIcon({ key: 'something_new' })).toBe('i-lucide-tag')
    expect(categoryIcon(null)).toBe('i-lucide-circle-question-mark')
  })
})
