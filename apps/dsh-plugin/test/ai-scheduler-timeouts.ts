import assert from 'node:assert/strict'
import { createAiScheduler } from '../dist/lib/ai-scheduler.js'
import { fakeAgent, harness, services, type FakeAgent } from './ai-scheduler-fixture.ts'

{
  const timers = harness()
  const turnTimers = harness()
  const cleanupTimers = harness()
  const value = fakeAgent()
  let elapsed = 0
  const scheduler = createAiScheduler({
    enabled: true,
    aiEnabled: true,
    environment: 'testnet',
    intervalMs: 60_000,
    turnTimeoutMs: 5_000,
    cleanupTimeoutMs: 1_000,
    deadlineNow: () => elapsed,
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer,
    setTurnTimer: turnTimers.setTimer,
    clearTurnTimer: turnTimers.clearTimer,
    setCleanupTimer: cleanupTimers.setTimer,
    clearCleanupTimer: cleanupTimers.clearTimer,
  })
  scheduler.configure(services(async () => value.handle))
  timers.runTimer()
  elapsed = 4_000
  await new Promise<void>((resolve) => setImmediate(resolve))
  assert.equal(scheduler.snapshot().state, 'running')
  assert.equal(
    turnTimers.queued[0]?.delayMs,
    1_000,
    'Agent creation consumes the same cycle deadline as the model turn',
  )
  value.resolveIdle()
  await new Promise<void>((resolve) => setImmediate(resolve))
  assert.equal(value.disposed, 1, 'a completed turn releases its handle')
  await scheduler.dispose()
}

{
  const timers = harness()
  const turnTimers = harness()
  const cleanupTimers = harness()
  const value = fakeAgent()
  const scheduler = createAiScheduler({
    enabled: true,
    aiEnabled: true,
    environment: 'testnet',
    intervalMs: 60_000,
    turnTimeoutMs: 5_000,
    cleanupTimeoutMs: 1_000,
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer,
    setTurnTimer: turnTimers.setTimer,
    clearTurnTimer: turnTimers.clearTimer,
    setCleanupTimer: cleanupTimers.setTimer,
    clearCleanupTimer: cleanupTimers.clearTimer,
  })
  scheduler.configure(services(async () => value.handle))
  timers.runTimer()
  await new Promise<void>((resolve) => setImmediate(resolve))
  turnTimers.runTimer()
  await new Promise<void>((resolve) => setImmediate(resolve))
  assert.equal(value.cancelled, 1, 'a timed-out model turn is cancelled')
  assert.equal(value.disposed, 1, 'a cancelled idle turn is disposed')
  assert.equal(scheduler.snapshot().state, 'backoff')
  assert.equal(timers.queued.length, 1, 'a confirmed cleanup permits bounded backoff')
  await scheduler.dispose()
}

{
  const timers = harness()
  const turnTimers = harness()
  const cleanupTimers = harness()
  const value = fakeAgent()
  let resolveCreation!: (handle: FakeAgent['handle']) => void
  let signal: AbortSignal | undefined
  const creation = new Promise<FakeAgent['handle']>((resolve) => {
    resolveCreation = resolve
  })
  const scheduler = createAiScheduler({
    enabled: true,
    aiEnabled: true,
    environment: 'testnet',
    intervalMs: 60_000,
    turnTimeoutMs: 5_000,
    cleanupTimeoutMs: 1_000,
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer,
    setTurnTimer: turnTimers.setTimer,
    clearTurnTimer: turnTimers.clearTimer,
    setCleanupTimer: cleanupTimers.setTimer,
    clearCleanupTimer: cleanupTimers.clearTimer,
  })
  scheduler.configure(
    services(async (options) => {
      signal = options.signal
      return creation
    }),
  )
  timers.runTimer()
  await Promise.resolve()
  turnTimers.runTimer()
  await new Promise<void>((resolve) => setImmediate(resolve))
  assert.equal(signal?.aborted, true)
  assert.equal(scheduler.snapshot().state, 'blocked', 'an unresolved create blocks new cycles')
  assert.equal(timers.queued.length, 0)
  resolveCreation(value.handle)
  await new Promise<void>((resolve) => setImmediate(resolve))
  assert.equal(value.cancelled, 1, 'a late handle is cancelled')
  assert.equal(value.disposed, 1, 'a late handle is disposed before backoff resumes')
  assert.equal(scheduler.snapshot().state, 'backoff')
  assert.equal(timers.queued.length, 1)
  await scheduler.dispose()
}

{
  const timers = harness()
  const turnTimers = harness()
  const cleanupTimers = harness()
  const value = fakeAgent(false)
  const scheduler = createAiScheduler({
    enabled: true,
    aiEnabled: true,
    environment: 'testnet',
    intervalMs: 60_000,
    turnTimeoutMs: 5_000,
    cleanupTimeoutMs: 1_000,
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer,
    setTurnTimer: turnTimers.setTimer,
    clearTurnTimer: turnTimers.clearTimer,
    setCleanupTimer: cleanupTimers.setTimer,
    clearCleanupTimer: cleanupTimers.clearTimer,
  })
  scheduler.configure(services(async () => value.handle))
  timers.runTimer()
  await new Promise<void>((resolve) => setImmediate(resolve))
  turnTimers.runTimer()
  await new Promise<void>((resolve) => setImmediate(resolve))
  cleanupTimers.runTimer()
  await new Promise<void>((resolve) => setImmediate(resolve))
  assert.equal(value.cancelled, 1)
  assert.equal(value.disposed, 0, 'an Agent that never becomes idle is not treated as released')
  assert.equal(scheduler.snapshot().state, 'blocked')
  assert.equal(scheduler.snapshot().reason, 'agent_cleanup_unconfirmed')
  assert.equal(timers.queued.length, 0, 'cleanup uncertainty cannot schedule an overlapping cycle')
  await scheduler.dispose()
}

{
  const timers = harness()
  const turnTimers = harness()
  const cleanupTimers = harness()
  const value = fakeAgent(false)
  const scheduler = createAiScheduler({
    enabled: true,
    aiEnabled: true,
    environment: 'internal_paper',
    intervalMs: 60_000,
    turnTimeoutMs: 5_000,
    cleanupTimeoutMs: 1_000,
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer,
    setTurnTimer: turnTimers.setTimer,
    clearTurnTimer: turnTimers.clearTimer,
    setCleanupTimer: cleanupTimers.setTimer,
    clearCleanupTimer: cleanupTimers.clearTimer,
  })
  scheduler.configure(services(async () => value.handle))
  timers.runTimer()
  await new Promise<void>((resolve) => setImmediate(resolve))
  const disposing = scheduler.dispose()
  assert.equal(value.cancelled, 1)
  cleanupTimers.runTimer()
  await disposing
  assert.equal(scheduler.snapshot().state, 'stopping', 'unload returns after its bounded cleanup wait')
  turnTimers.runTimer()
  await new Promise<void>((resolve) => setImmediate(resolve))
  cleanupTimers.runTimer()
  await new Promise<void>((resolve) => setImmediate(resolve))
}
