import { describe, expect, it } from 'vitest'
import { yearParam } from '~/utils/capitalIncome'

describe('yearParam', () => {
  it('takes years the API accepts', () => {
    expect(yearParam('1970', 2026)).toBe(1970)
    expect(yearParam('2027', 2026)).toBe(2027)
  })
  it('ignores everything else', () => {
    for (const value of ['1969', '2028', '26', '2026.5', ' 2026', 'x', '', undefined, null, ['2026']]) {
      expect(yearParam(value, 2026), String(value)).toBeUndefined()
    }
  })
})
