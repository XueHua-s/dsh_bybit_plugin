import assert from 'node:assert/strict'
import { fork } from 'node:child_process'
import { once } from 'node:events'
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createAiScheduler, type AiLoopSnapshot, type ScheduledDecisionReceipt } from '../dist/lib/ai-scheduler.js'
import { createAiLoopCycle } from '../dist/lib/ai-scheduler-cycle.js'
import { fakeAgent, harness, services } from './ai-scheduler-fixture.ts'

const original = { kind: 'paper', requestId: 'first-cycle:BTCUSDT:decision-one', sessionId: 'paper-check' } as const
const mode = process.argv[2]
if (mode === 'child') {
  const stateFile = process.argv[3]
  const cycleId = process.argv[4]
  assert.ok(stateFile && cycleId)
  const timers = harness()
  const seen: string[] = []
  let now = 1_000_000
  let count = 0
  let reconciled = false
  let agent = fakeAgent()
  let receipt: ScheduledDecisionReceipt | undefined
  const scheduler = createAiScheduler({
    stateFile,
    environment: 'internal_paper',
    enabled: true,
    aiEnabled: true,
    intervalMs: 60_000,
    now: () => now,
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer,
    createSessionId: () => (count === 0 ? cycleId : `${cycleId}-${count + 1}`),
    async reconcileDispatch(dispatch) {
      assert.deepEqual(dispatch, original)
      seen.push(dispatch.requestId)
      return reconciled
    },
  })
  scheduler.configure(
    services(async () => {
      count += 1
      agent = fakeAgent()
      return agent.handle
    }),
  )
  process.on('message', async (command: unknown) => {
    if (command === 'tick') {
      now += timers.queued[0]?.delayMs ?? 0
      timers.runTimer()
    } else if (command === 'dispatch') {
      const reserved = scheduler.reserveDecisionReceipt('first-cycle', 'BTCUSDT')
      assert.equal(reserved?.kind, 'reserved')
      receipt = reserved.receipt
      assert.equal(receipt.beginDispatch(original), true)
    } else if (command === 'check-old') {
      assert.equal(scheduler.reserveDecisionReceipt('first-cycle', 'BTCUSDT'), undefined)
    } else if (command === 'confirm') reconciled = true
    else if (command === 'complete') {
      receipt?.commit('decision-one', 'open')
      agent.resolveIdle()
    } else if (command === 'dispose') await scheduler.dispose()
    else throw new Error('unknown fixture command')
    await new Promise<void>((resolve) => setImmediate(resolve))
    process.send?.({ snapshot: scheduler.snapshot(), count, seen })
  })
} else {
  const expiringCycle = createAiLoopCycle('expiring-cycle', null, () => 0)
  let withinDeadline = true
  const expiring = expiringCycle.reserve('BTCUSDT', {
    canDispatch: () => withinDeadline,
    checkpoint: () => {
      withinDeadline = false
      return true
    },
    uncertain: () => assert.fail('checkpoint delay must prevent dispatch'),
  })
  assert.equal(expiring?.kind, 'reserved')
  assert.equal(expiring.receipt.beginDispatch(original), false)
  expiring.receipt.release()
  assert.deepEqual(expiringCycle.recovery().pending, [])

  type Reply = { snapshot: AiLoopSnapshot; count: number; seen: string[] }
  type Command = 'tick' | 'dispatch' | 'check-old' | 'confirm' | 'complete' | 'dispose'
  const work = await mkdtemp(join(tmpdir(), 'bybit-ai-loop-recovery-'))
  const children: ReturnType<typeof fork>[] = []
  function host(path: string) {
    const cycleId = children.length === 0 ? 'first-cycle' : `new-cycle-${children.length}`
    const process = fork(fileURLToPath(import.meta.url), ['child', path, cycleId], {
      stdio: ['ignore', 'ignore', 'inherit', 'ipc'],
    })
    children.push(process)
    return {
      async step(command: Command): Promise<Reply> {
        const answer = once(process, 'message', { signal: AbortSignal.timeout(5_000) })
        process.send(command)
        const [reply] = await answer
        return reply as Reply
      },
      async kill() {
        const exited = once(process, 'exit', { signal: AbortSignal.timeout(5_000) })
        assert.equal(process.kill('SIGKILL'), true)
        await exited
      },
    }
  }

  try {
    const state = join(work, 'state.json')
    const leader = host(state)
    assert.equal((await leader.step('tick')).snapshot.state, 'running')
    const intent = await leader.step('dispatch')
    assert.deepEqual(intent.snapshot.pendingRecovery, [original])
    const disk = JSON.parse(await readFile(`${state}.ai-loop.internal_paper.json`, 'utf8'))
    assert.deepEqual(disk.cycle, { id: 'first-cycle', pending: [original] })

    const standby = host(state)
    const waiting = await standby.step('tick')
    assert.equal(waiting.count, 0)
    assert.equal(waiting.snapshot.reason, 'scheduler_owned_by_another_host')
    await leader.kill()

    const missing = await standby.step('tick')
    assert.equal(missing.count, 0)
    assert.equal(missing.snapshot.state, 'blocked')
    assert.equal(missing.snapshot.reason, 'scheduler_dispatch_reconciliation_required')
    assert.deepEqual(missing.seen, [original.requestId])
    await standby.step('confirm')
    const recovered = await standby.step('tick')
    assert.equal(recovered.count, 0)
    assert.equal(recovered.snapshot.consecutiveFailures, 1)
    assert.equal(recovered.snapshot.reason, 'scheduler_interrupted_cycle_recovered')
    assert.deepEqual(recovered.seen, [original.requestId, original.requestId])
    assert.equal((await standby.step('tick')).count, 1)
    await standby.step('check-old')
    const complete = await standby.step('complete')
    assert.equal(complete.snapshot.lastRun?.outcome, 'completed')
    assert.equal(complete.snapshot.consecutiveFailures, 0)
    await standby.step('dispose')

    const following = host(state)
    const resumed = await following.step('tick')
    assert.equal(resumed.count, 0)
    assert.equal(resumed.snapshot.lastRun?.outcome, 'completed')
    assert.equal(resumed.snapshot.nextRunAt, complete.snapshot.nextRunAt)
    assert.equal((await following.step('tick')).count, 1)
    await following.kill()

    const noWrite = host(state)
    const crashBeforeDispatch = await noWrite.step('tick')
    assert.equal(crashBeforeDispatch.snapshot.reason, 'scheduler_interrupted_cycle_recovered')
    assert.deepEqual(crashBeforeDispatch.seen, [])
    assert.equal(crashBeforeDispatch.count, 0)
    assert.equal((await noWrite.step('tick')).count, 1)
    await noWrite.kill()
    const secondCrash = host(state)
    assert.equal((await secondCrash.step('tick')).snapshot.consecutiveFailures, 2)
    assert.equal((await secondCrash.step('tick')).count, 1)
    await secondCrash.kill()
    const thirdCrash = host(state)
    const latched = await thirdCrash.step('tick')
    assert.equal(latched.count, 0)
    assert.equal(latched.snapshot.state, 'blocked')
    assert.equal(latched.snapshot.consecutiveFailures, 3)
    await thirdCrash.step('dispose')
    const afterLatch = host(state)
    assert.equal((await afterLatch.step('tick')).snapshot.reason, 'three_consecutive_agent_cycle_failures')
    await afterLatch.step('dispose')

    const malformed = join(work, 'malformed.json')
    await writeFile(`${malformed}.ai-loop.internal_paper.json`, '{"version":1}')
    const protectedHost = host(malformed)
    const invalid = await protectedHost.step('tick')
    assert.equal(invalid.count, 0)
    assert.equal(invalid.snapshot.reason, 'scheduler_checkpoint_unavailable')
    assert.equal(await readFile(`${malformed}.ai-loop.internal_paper.json`, 'utf8'), '{"version":1}')
    console.log('ok cross-process lease, hard-stop recovery, original receipt, durable cadence and corrupt checkpoint')
  } finally {
    await Promise.all(
      children.map(async (child) => {
        if (child.exitCode !== null || child.signalCode !== null) return
        const exited = once(child, 'exit')
        child.kill('SIGKILL')
        await exited
      }),
    )
    await rm(work, { recursive: true, force: true })
  }
}
