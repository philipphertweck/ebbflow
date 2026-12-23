import { describe, expect, it } from 'vitest'
import { activeFilters, apiQuery, filterQuery, NO_FILTERS, parseFilters } from '~/utils/filters'

const all = { account: '3', category: 'none', q: 'kino', from: '2026-11-01', to: '2026-11-30', tag: 'Urlaub 2026' }

describe('transaction filters in the URL', () => {
  it('round-trips', () => expect(parseFilters(filterQuery(all))).toEqual(all))
  it('omits what is not set', () => expect(filterQuery(NO_FILTERS)).toEqual({}))
  it('ignores invalid values', () => expect(parseFilters({
    account: '1; drop', category: '99999999999', q: ['a', 'b'], from: '2026-02-30', to: null
  })).toEqual(NO_FILTERS))
  it('ignores an over-long search', () => expect(parseFilters({ q: 'x'.repeat(101) }).q).toBe(''))
  it('ignores an over-long tag', () => expect(parseFilters({ tag: 'x'.repeat(51) }).tag).toBe(''))
  it('builds the API query', () => {
    expect(apiQuery(all)).toEqual({
      account_id: '3', uncategorized: true, q: 'kino', date_from: '2026-11-01', date_to: '2026-11-30', tag: 'Urlaub 2026'
    })
    expect(apiQuery({ ...NO_FILTERS, category: '7', q: '  ' })).toEqual({ category_id: '7' })
  })
})

describe('filter chips', () => {
  it('lists the set filters except the search term', () => {
    expect(activeFilters(NO_FILTERS)).toEqual([])
    expect(activeFilters({ ...NO_FILTERS, q: 'x', account: '1', to: '2026-01-31' })).toEqual(['account', 'to'])
  })
})
