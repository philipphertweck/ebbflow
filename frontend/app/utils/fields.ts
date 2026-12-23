import type { Translate } from '~/utils/i18n'
// Only the credential fields we know are translated; any other name shows the server's label.
export function fieldLabel(t: Translate, field: { name: string, label: string }): string {
  return ['login', 'pin', 'phone'].includes(field.name) ? t(`fields.${field.name}`) : field.label
}

// Keyboard and autofill hints. Only Trade Republic's PIN is digits only; other banks allow letters.
export function fieldAttrs(connectorId: string, name: string): { type?: 'tel', autocomplete?: string, inputmode?: 'tel' | 'numeric' } {
  if (name === 'phone') return { type: 'tel', autocomplete: 'tel', inputmode: 'tel' }
  return name === 'pin' && connectorId === 'trade_republic' ? { inputmode: 'numeric' } : {}
}
