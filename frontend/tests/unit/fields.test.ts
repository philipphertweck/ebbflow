import { describe, expect, it } from 'vitest'
import { fieldAttrs, fieldLabel } from '~/utils/fields'
import type { Translate } from '~/utils/i18n'

const t: Translate = (k, n) => n ? `${k} ${JSON.stringify(n)}` : k

describe('fieldLabel', () => {
  it('translates login, pin and phone', () => {
    expect(fieldLabel(t, { name: 'pin', label: 'PIN' })).toBe('fields.pin')
    expect(fieldLabel(t, { name: 'login', label: 'Login' })).toBe('fields.login')
    expect(fieldLabel(t, { name: 'phone', label: 'Phone number' })).toBe('fields.phone')
  })
  it('keeps the server label for unknown names', () => {
    expect(fieldLabel(t, { name: 'iban', label: 'IBAN' })).toBe('IBAN')
  })
})

describe('fieldAttrs', () => {
  it('asks for a phone keyboard', () => {
    expect(fieldAttrs('trade_republic', 'phone')).toEqual({ type: 'tel', autocomplete: 'tel', inputmode: 'tel' })
  })
  it('asks for digits only for the Trade Republic PIN', () => {
    expect(fieldAttrs('trade_republic', 'pin')).toEqual({ inputmode: 'numeric' })
    expect(fieldAttrs('dkb', 'pin')).toEqual({})
  })
})
