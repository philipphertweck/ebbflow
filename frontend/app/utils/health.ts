import type { components } from '~/types/api'

export type HealthResponse = components['schemas']['HealthResponse']

export function healthLabel(health: HealthResponse | null): {
  tone: 'success' | 'warning' | 'error'
  text: string
} {
  if (!health) return { tone: 'error', text: 'Backend is not reachable' }
  if (health.status === 'ok') return { tone: 'success', text: 'Backend and database are running' }
  return { tone: 'warning', text: 'Backend is running, database is unreachable' }
}
