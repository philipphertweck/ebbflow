import { describe, expect, it } from 'vitest'
import { healthLabel } from '~/utils/health'

describe('healthLabel', () => {
  it('reports ok', () => {
    expect(healthLabel({ status: 'ok', database: 'ok' })).toEqual({
      tone: 'success',
      text: 'Backend and database are running'
    })
  })
  it('reports degraded', () => {
    expect(healthLabel({ status: 'degraded', database: 'unreachable' })).toEqual({
      tone: 'warning',
      text: 'Backend is running, database is unreachable'
    })
  })
  it('reports unreachable backend', () => {
    expect(healthLabel(null)).toEqual({ tone: 'error', text: 'Backend is not reachable' })
  })
})
