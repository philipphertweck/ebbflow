import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { components } from '~/types/api'
import { createRunPoller } from '~/utils/poller'
import { startSyncAndClear } from '~/utils/sync'

type SyncRunOut = components['schemas']['SyncRunOut']
const run = (status: SyncRunOut['status']): SyncRunOut => ({
  id: 1, connection_id: 1, status, message: null, error: null,
  started_at: '2026-12-13T10:00:00Z', finished_at: null
})

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

describe('createRunPoller', () => {
  it('polls every interval and reports updates', async () => {
    const fetchRun = vi.fn().mockResolvedValue(run('running'))
    const onUpdate = vi.fn()
    createRunPoller({ fetchRun, onUpdate, intervalMs: 1000 }).start()
    await vi.advanceTimersByTimeAsync(3000)
    expect(fetchRun).toHaveBeenCalledTimes(3)
    expect(onUpdate).toHaveBeenCalledTimes(3)
  })

  it('stops on a terminal status', async () => {
    const fetchRun = vi.fn().mockResolvedValueOnce(run('running')).mockResolvedValue(run('done'))
    createRunPoller({ fetchRun, onUpdate: vi.fn() }).start()
    await vi.advanceTimersByTimeAsync(5000)
    expect(fetchRun).toHaveBeenCalledTimes(2)
    expect(vi.getTimerCount()).toBe(0)
  })

  it('stops on 404 but survives other errors', async () => {
    const fetchRun = vi.fn()
      .mockRejectedValueOnce({ statusCode: 500 })
      .mockRejectedValueOnce({ statusCode: 404 })
    createRunPoller({ fetchRun, onUpdate: vi.fn() }).start()
    await vi.advanceTimersByTimeAsync(5000)
    expect(fetchRun).toHaveBeenCalledTimes(2)
    expect(vi.getTimerCount()).toBe(0)
  })

  it('stops when the session is gone', async () => {
    const fetchRun = vi.fn().mockRejectedValue({ statusCode: 401 })
    createRunPoller({ fetchRun, onUpdate: vi.fn() }).start()
    await vi.advanceTimersByTimeAsync(5000)
    expect(fetchRun).toHaveBeenCalledTimes(1)
  })

  it('does not overlap in-flight polls', async () => {
    let resolve!: (r: SyncRunOut) => void
    const fetchRun = vi.fn(() => new Promise<SyncRunOut>(r => (resolve = r)))
    createRunPoller({ fetchRun, onUpdate: vi.fn() }).start()
    await vi.advanceTimersByTimeAsync(3000)
    expect(fetchRun).toHaveBeenCalledTimes(1)
    resolve(run('running'))
    await vi.advanceTimersByTimeAsync(1000)
    expect(fetchRun).toHaveBeenCalledTimes(2)
  })

  it('stop clears the interval and is sticky', async () => {
    const fetchRun = vi.fn().mockResolvedValue(run('running'))
    const p = createRunPoller({ fetchRun, onUpdate: vi.fn() })
    p.start()
    p.stop()
    expect(vi.getTimerCount()).toBe(0)
    p.start()
    expect(vi.getTimerCount()).toBe(0)
    await vi.advanceTimersByTimeAsync(3000)
    expect(fetchRun).not.toHaveBeenCalled()
  })

  it('ignores a response that arrives after stop', async () => {
    let resolve!: (r: SyncRunOut) => void
    const onUpdate = vi.fn()
    const p = createRunPoller({ fetchRun: () => new Promise<SyncRunOut>(r => (resolve = r)), onUpdate })
    p.start()
    await vi.advanceTimersByTimeAsync(1000)
    p.stop()
    resolve(run('running'))
    await vi.advanceTimersByTimeAsync(0)
    expect(onUpdate).not.toHaveBeenCalled()
  })

  it('does not start polling when start() follows a close during an in-flight request', async () => {
    let resolve!: () => void
    const p = createRunPoller({ fetchRun: vi.fn().mockResolvedValue(run('running')), onUpdate: vi.fn() })
    const startRequest = new Promise<void>(r => (resolve = r))
    const afterStart = startRequest.then(() => p.start()) // what the dialog does after startSync
    p.stop() // dialog closed meanwhile
    resolve()
    await afterStart
    expect(vi.getTimerCount()).toBe(0)
  })
})

describe('startSyncAndClear', () => {
  it('passes a copy and clears secrets after success', async () => {
    const secrets = reactiveLike({ pin: '1234' })
    const start = vi.fn().mockResolvedValue({ run_id: 1 })
    await expect(startSyncAndClear(secrets, start)).resolves.toEqual({ run_id: 1 })
    expect(start).toHaveBeenCalledWith({ pin: '1234' })
    expect(secrets.pin).toBe('')
  })
  it('clears secrets after a failed start and rethrows', async () => {
    const secrets = reactiveLike({ pin: '1234' })
    await expect(startSyncAndClear(secrets, () => Promise.reject(new Error('x')))).rejects.toThrow('x')
    expect(secrets.pin).toBe('')
  })
})

function reactiveLike<T extends Record<string, string>>(o: T): T {
  return o
}
