import type { AgentHandle } from './ai-agent-services.js'
import { withDeadline } from './ai-scheduler-timing.js'

type Timer = ReturnType<typeof setTimeout>

/** Cancel each Agent once and share the result of its bounded disposal. */
export function createAiAgentCleanup(
  timeoutMs: number,
  setTimer: (callback: () => void, delayMs: number) => Timer,
  clearTimer: (timer: Timer) => void,
) {
  const cancelled = new WeakSet<AgentHandle>()
  const cleanups = new WeakMap<AgentHandle, Promise<boolean>>()
  function cancel(handle: AgentHandle): void {
    if (cancelled.has(handle)) return
    cancelled.add(handle)
    try {
      handle.agent.cancel({ kind: 'disposed' })
    } catch {
      /* active work is still awaited */
    }
  }

  function disposeHandle(handle: AgentHandle, cancelFirst: boolean): Promise<boolean> {
    if (cancelFirst) cancel(handle)
    const previous = cleanups.get(handle)
    if (previous !== undefined) return previous
    const cleanup = (async () => {
      try {
        const idle = await withDeadline(handle.agent.whenIdle(), timeoutMs, setTimer, clearTimer)
        if (idle.timedOut) return false
        const result = await withDeadline(handle.dispose(), timeoutMs, setTimer, clearTimer)
        return !result.timedOut
      } catch {
        return false
      }
    })()
    cleanups.set(handle, cleanup)
    return cleanup
  }
  return { cancel, disposeHandle }
}
