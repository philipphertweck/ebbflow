import type { Translate } from '~/utils/i18n'
import type { components } from '~/types/api'

export type HealthResponse = components['schemas']['HealthResponse']

export function healthLabel(t: Translate, health: HealthResponse | null): {
  tone: 'success' | 'warning' | 'error'
  text: string
} {
  if (!health) return { tone: 'error', text: t('health.unreachable') }
  if (health.status === 'ok') return { tone: 'success', text: t('health.ok') }
  return { tone: 'warning', text: t('health.dbDown') }
}
