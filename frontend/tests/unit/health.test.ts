import { describe, expect, it } from 'vitest'
import { healthLabel } from '~/utils/health'
import type { Translate } from '~/utils/i18n'

const t: Translate = (k, n) => n ? `${k} ${JSON.stringify(n)}` : k

describe('healthLabel', () => {
  it('reports ok', () => {
    expect(healthLabel(t, { status: 'ok', database: 'ok' })).toEqual({
      tone: 'success',
      text: 'health.ok'
    })
  })
  it('reports degraded', () => {
    expect(healthLabel(t, { status: 'degraded', database: 'unreachable' })).toEqual({
      tone: 'warning',
      text: 'health.dbDown'
    })
  })
  it('reports unreachable backend', () => {
    expect(healthLabel(t, null)).toEqual({ tone: 'error', text: 'health.unreachable' })
  })
})
