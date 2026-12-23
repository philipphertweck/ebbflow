import { errorStatus } from '~/utils/errors'
import { isLive, type SyncRunOut } from '~/utils/sync'

export function createRunPoller(opts: {
  fetchRun: () => Promise<SyncRunOut>
  onUpdate: (run: SyncRunOut) => void
  intervalMs?: number
}) {
  let timer: ReturnType<typeof setInterval> | undefined
  let inflight = false
  let stopped = false

  function stop() {
    stopped = true // sticky: a start() after stop() (e.g. a late start response) does nothing
    clearInterval(timer)
    timer = undefined
  }

  async function tick() {
    if (inflight || stopped) return
    inflight = true
    try {
      const run = await opts.fetchRun()
      if (stopped) return
      opts.onUpdate(run)
      if (!isLive(run.status)) stop()
    } catch (e) {
      if ([401, 404].includes(errorStatus(e))) stop() // logged out or run gone; others are transient
    } finally {
      inflight = false
    }
  }

  function start() {
    if (stopped || timer) return
    timer = setInterval(tick, opts.intervalMs ?? 1000)
  }

  return { start, stop }
}
