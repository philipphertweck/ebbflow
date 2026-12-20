import type { Translate } from '~/utils/i18n'
// Only the credential fields we know are translated; any other name shows the server's label.
export function fieldLabel(t: Translate, field: { name: string, label: string }): string {
  return field.name === 'login' || field.name === 'pin' ? t(`fields.${field.name}`) : field.label
}
