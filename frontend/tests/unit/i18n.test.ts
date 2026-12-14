import { describe, expect, it } from 'vitest'
import de from '../../i18n/locales/de.json'
import en from '../../i18n/locales/en.json'
import { intlLocale } from '~/utils/i18n'

function flatten(o: Record<string, unknown>, prefix = ''): [string, unknown][] {
  return Object.entries(o).flatMap(([k, v]) =>
    v && typeof v === 'object' ? flatten(v as Record<string, unknown>, `${prefix}${k}.`) : [[`${prefix}${k}`, v]]
  )
}

describe('intlLocale', () => {
  it('maps en to en-GB', () => expect(intlLocale('en')).toBe('en-GB'))
  it('maps everything else to de-DE', () => {
    for (const l of ['de', 'fr', '']) expect(intlLocale(l)).toBe('de-DE')
  })
})

describe('locale files', () => {
  it('locale files have identical keys', () => {
    const d = flatten(de), e = flatten(en)
    expect(d.map(([k]) => k).sort()).toEqual(e.map(([k]) => k).sort())
    for (const [k, v] of [...d, ...e]) expect(v, k).not.toBe('')
  })
})
