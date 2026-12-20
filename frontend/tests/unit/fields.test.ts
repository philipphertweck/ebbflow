import { describe, expect, it } from 'vitest'
import { fieldLabel } from '~/utils/fields'
import type { Translate } from '~/utils/i18n'

const t: Translate = (k, n) => n ? `${k} ${JSON.stringify(n)}` : k

describe('fieldLabel', () => {
  it('translates login and pin', () => {
    expect(fieldLabel(t, { name: 'pin', label: 'PIN' })).toBe('fields.pin')
    expect(fieldLabel(t, { name: 'login', label: 'Login' })).toBe('fields.login')
  })
  it('keeps the server label for unknown names', () => {
    expect(fieldLabel(t, { name: 'iban', label: 'IBAN' })).toBe('IBAN')
  })
})
