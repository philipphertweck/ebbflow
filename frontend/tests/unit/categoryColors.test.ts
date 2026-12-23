import { describe, expect, it } from 'vitest'
import de from '../../i18n/locales/de.json'
import { CATEGORY_HUES, categoryColor } from '~/utils/categoryColors'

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
