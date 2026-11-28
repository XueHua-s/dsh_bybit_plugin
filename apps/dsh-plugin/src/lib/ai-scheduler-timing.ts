const MIN_INTERVAL_MS = 60_000
const MAX_INTERVAL_MS = 24 * 60 * 60_000

type DeadlineResult<T> = { timedOut: false; value: T } | { timedOut: true }

/** Bound configuration to a quiet, cancellable cadence. */
export function clampAiLoopInterval(value: number): number {
  if (!Number.isFinite(value)) return 15 * 60_000
  return Math.min(Math.max(Math.trunc(value), MIN_INTERVAL_MS), MAX_INTERVAL_MS)
}

export async function withDeadline<T>(
  work: Promise<T>,
  timeoutMs: number,
  setTimer: (callback: () => void, delayMs: number) => ReturnType<typeof setTimeout>,
  clearTimer: (timer: ReturnType<typeof setTimeout>) => void,
): Promise<DeadlineResult<T>> {
  if (timeoutMs === 0) return { timedOut: false, value: await work }
  let timer: ReturnType<typeof setTimeout> | undefined
  const deadline = new Promise<DeadlineResult<T>>((resolve) => {
    timer = setTimer(() => resolve({ timedOut: true }), timeoutMs)
  })
  try {
    return await Promise.race([work.then((value) => ({ timedOut: false as const, value })), deadline])
  } finally {
    if (timer !== undefined) clearTimer(timer)
  }
}

export async function withinCycleDeadline<T>(
  work: Promise<T>,
  deadlineAt: number | undefined,
  now: () => number,
  setTimer: (callback: () => void, delayMs: number) => ReturnType<typeof setTimeout>,
  clearTimer: (timer: ReturnType<typeof setTimeout>) => void,
): Promise<DeadlineResult<T>> {
  if (deadlineAt === undefined) return { timedOut: false, value: await work }
  const remainingMs = deadlineAt - now()
  if (remainingMs <= 0) {
    void work.catch(() => undefined)
    return { timedOut: true }
  }
  return withDeadline(work, remainingMs, setTimer, clearTimer)
}
