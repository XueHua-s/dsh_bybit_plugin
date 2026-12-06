import assert from 'node:assert/strict'
import { createAiScheduler, MAINNET_LOOP_TOOL_ALLOWLIST } from '../dist/lib/ai-scheduler.js'
import { fakeAgent, harness, services } from './ai-scheduler-fixture.ts'

{
  const timers = harness()
  const scheduler = createAiScheduler({
    enabled: true,
    aiEnabled: true,
    environment: 'live',
    intervalMs: 60_000,
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer,
  })
  assert.equal(scheduler.snapshot().state, 'environment_rejected')
  assert.equal(scheduler.snapshot().reason, 'environment_not_allowed')
  scheduler.configure(
    services(async () => {
      throw new Error('mainnet must remain closed')
    }),
  )
  assert.equal(timers.queued.length, 0)
  await scheduler.dispose()
}

{
  const timers = harness()
  const value = fakeAgent()
  let allowlist: readonly string[] | undefined
  let prompt: { name: string; text: string } | undefined
  const scheduler = createAiScheduler({
    enabled: true,
    aiEnabled: true,
    environment: 'live',
    nativeMainnet: true,
    intervalMs: 60_000,
    now: () => 0,
    createSessionId: () => 'mainnet-cycle',
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer,
  })
  scheduler.configure(
    services(async ({ setup }) => {
      setup({
        tools: {
          restrict: ({ allow }) => {
            allowlist = allow
          },
        },
        systemPrompt: {
          section: (section) => {
            prompt = section
          },
        },
      })
      return value.handle
    }),
  )
  timers.runTimer()
  await new Promise<void>((resolve) => setImmediate(resolve))
  assert.deepEqual(allowlist, MAINNET_LOOP_TOOL_ALLOWLIST)
  assert.equal(prompt?.name, 'bybit-quant:background-mainnet-v1')
  assert.match(prompt?.text ?? '', /at most one bounded strategy proposal/)
  assert.match(prompt?.text ?? '', /Never resubmit an uncertain request with a new ID/)
  assert.ok(!MAINNET_LOOP_TOOL_ALLOWLIST.some((name) => /credential|activate|cancel|order/i.test(name)))

  const first = scheduler.reserveDecisionReceipt('mainnet-cycle', 'mainnet_strategy')
  assert.equal(first?.kind, 'reserved')
  const duplicate = scheduler.reserveDecisionReceipt('mainnet-cycle', 'mainnet_strategy')
  assert.equal(duplicate?.kind, 'pending')
  if (first?.kind === 'reserved') {
    assert.equal(first.receipt.beginDispatch({ kind: 'mainnet', requestId: 'mainnet-cycle', sessionId: 'owner' }), true)
    assert.deepEqual(first.receipt.commit('mainnet-cycle', 'queued'), {
      decisionId: 'mainnet-cycle',
      status: 'queued',
      persistedAt: 0,
    })
  }
  const replay = scheduler.reserveDecisionReceipt('mainnet-cycle', 'mainnet_strategy')
  assert.deepEqual(replay, { kind: 'duplicate', decisionId: 'mainnet-cycle', status: 'queued', persistedAt: 0 })
  value.resolveIdle()
  await new Promise<void>((resolve) => setImmediate(resolve))
  await scheduler.dispose()
}

{
  const timers = harness()
  const value = fakeAgent()
  let entryRevision = 4
  let entryChecks = 0
  const scheduler = createAiScheduler({
    enabled: true,
    aiEnabled: true,
    environment: 'live',
    nativeMainnet: true,
    intervalMs: 60_000,
    createSessionId: () => 'mainnet-revision-cycle',
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer,
    entryGate: async () => ({ allowed: true, revision: entryRevision++ + entryChecks++ }),
  })
  scheduler.configure(
    services(async ({ setup }) => {
      setup({ tools: { restrict() {} }, systemPrompt: { section() {} } })
      return value.handle
    }),
  )
  timers.runTimer()
  await new Promise<void>((resolve) => setImmediate(resolve))
  assert.equal(entryChecks, 2)
  assert.equal(value.followups, 1, 'a fresh Mainnet reconciliation revision must not cancel the cycle')
  value.resolveIdle()
  await new Promise<void>((resolve) => setImmediate(resolve))
  await scheduler.dispose()
}

console.log('ok AI Mainnet loop: opt-in gate, owner-only allow-list, bounded single proposal and receipt replay')
