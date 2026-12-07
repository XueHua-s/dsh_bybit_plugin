/** Built Host tool → capability-authenticated sandbox owner, including scheduler recovery. */
import assert from 'node:assert/strict'
import { writeSync } from 'node:fs'
import { readFile } from 'node:fs/promises'
import { dirname, join } from 'node:path'
import { setTimeout as pause } from 'node:timers/promises'
import { apply } from '../dist/index.js'
import type { MainnetStrategyPlan, MainnetStrategyReceipt } from '@bybit-quant/quant-api-client'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.ts'
import { services } from './ai-scheduler-fixture.ts'

const [origin, observe, propose, session, mode, originalId] = process.argv.slice(2)
assert.ok(origin && observe && propose && session)
assert.ok(mode === 'submit' || mode === 'interrupt' || mode === 'recover' || mode === 'recover-missing')
const stateName = mode === 'interrupt' || mode === 'recover-missing' ? 'host-interrupt-state' : 'host-fixture-state'
const stateFile = join(dirname(observe), `${stateName}.json`)
const checkpoint = async () =>
  JSON.parse(await readFile(`${stateFile}.ai-loop.live.json`, 'utf8')) as {
    cycle: { pending: Array<{ requestId: string }> } | null
    nextRunAt: number | null
    consecutiveFailures: number
  }
const tools = new Map<string, ToolDefinition>()
const disposers: Array<() => void | Promise<void>> = []
const signal = AbortSignal.timeout(mode === 'recover-missing' ? 15_000 : 45_000)
if (mode === 'interrupt') {
  const fetch = globalThis.fetch
  globalThis.fetch = async (input, init) => {
    if (
      input instanceof Request &&
      input.method === 'POST' &&
      new URL(input.url).pathname.endsWith('/strategy-requests')
    ) {
      const proposal = (await input.json()) as { request_id: string }
      assert.equal((await checkpoint()).cycle?.pending[0]?.requestId, proposal.request_id)
      writeSync(1, JSON.stringify(proposal))
      process.kill(process.pid, 'SIGKILL')
      throw new Error('expected Host interruption')
    }
    return fetch(input, init)
  }
}
async function invoke<T>(name: string, args: Record<string, unknown>) {
  const result = (await tools.get(name)!.execute(args, { signal })) as { ok: boolean; code?: string; data: T }
  assert.equal(result.ok, true, name + ' ' + JSON.stringify(result))
  return result.data
}
let submitted: Record<string, unknown> | undefined
let failure: unknown
let injectionCount = 0
let agentCreationCount = 0
const agents = services(async ({ sessionId, setup }) => {
  agentCreationCount += 1
  assert.ok(mode === 'submit' || mode === 'interrupt', 'recovery must preserve the scheduler interval')
  setup({
    tools: { restrict: ({ allow }) => assert.ok(allow.includes('quant_request_mainnet_strategy')) },
    systemPrompt: { section() {} },
  })
  let turn: Promise<void> | undefined
  async function submit() {
    const plan = await invoke<MainnetStrategyPlan>('quant_get_mainnet_strategy_plan', {})
    assert.ok(plan.grant_active && plan.grant_digest && plan.choices[0])
    await pause(350)
    const newerPlan = await invoke<MainnetStrategyPlan>('quant_get_mainnet_strategy_plan', {})
    assert.ok(newerPlan.reconciliation_revision > plan.reconciliation_revision)
    const args = {
      cycle_id: sessionId,
      grant_digest: plan.grant_digest,
      generation: plan.generation,
      reconciliation_revision: plan.reconciliation_revision,
      ...plan.choices[0],
      target_exposure: '0.5',
    }
    const receipt = await invoke<MainnetStrategyReceipt>('quant_request_mainnet_strategy', args)
    assert.equal(receipt.request_id, sessionId)
    assert.equal(receipt.outcome, 'queued')
    assert.equal(receipt.proposal_revision, plan.reconciliation_revision)
    assert.ok(receipt.bound_revision !== null && receipt.bound_revision !== undefined)
    assert.ok(receipt.bound_revision > receipt.proposal_revision)
    submitted = { ...args, environment: 'mainnet', session_id: session, request_id: sessionId }
  }
  return {
    agent: {
      followup() {
        turn = submit().catch((error: unknown) => {
          failure = error
        })
      },
      async whenIdle() {
        await turn
      },
      cancel() {},
    },
    async dispose() {},
  }
})
const ctx: PluginContext = {
  logger() {
    return { info() {}, warn() {} }
  },
  tools: {
    register(tool) {
      tools.set(tool.name, tool)
    },
  },
  credentials: {
    async resolve() {
      throw new Error('unexpected credential lookup')
    },
  },
  systemPrompt: { section() {} },
  effect(factory) {
    const dispose = factory()
    if (dispose) disposers.unshift(dispose)
  },
  inject(_, use) {
    injectionCount += 1
    use({ ...agents, effect: ctx.effect, connection: { fetch: { register() {} } } })
  },
}
try {
  apply(ctx, {
    env: 'live',
    aiBackgroundEnvironment: 'live',
    aiBackgroundLoopEnabled: true,
    stateFile,
    credentialsFile: join(dirname(observe), 'unused-credentials.json'),
    mainnetSessionId: session,
    mainnetObservationSocket: observe,
    mainnetProposalSocket: propose,
    mainnetStatusBaseUrl: origin,
  })
  if (mode === 'submit' || mode === 'interrupt') {
    while (submitted === undefined) {
      if (signal.aborted) {
        let saved: unknown = null
        try {
          saved = await checkpoint()
        } catch {
          /* No scheduler checkpoint means the cycle never entered its normal state machine. */
        }
        throw new Error(
          `probe deadline expired: injections=${injectionCount}, agentCreations=${agentCreationCount}, ` +
            `checkpoint=${JSON.stringify(saved)}`,
        )
      }
      if (failure) throw failure
      await pause(10)
    }
    assert.equal((await checkpoint()).cycle?.pending[0]?.requestId, submitted.request_id)
    process.stdout.write(JSON.stringify(submitted))
  } else {
    assert.equal((await checkpoint()).cycle?.pending[0]?.requestId, originalId)
    if (mode === 'recover') {
      const receipt = await invoke<MainnetStrategyReceipt>('quant_get_mainnet_strategy_receipt', {
        request_id: originalId,
      })
      assert.equal(receipt.leg.command_state, 'filled')
    }
    while ((await checkpoint()).cycle !== null) {
      assert.equal(signal.aborted, false, 'scheduler did not clear the original request checkpoint')
      await pause(10)
    }
    const restored = await checkpoint()
    assert.equal(restored.consecutiveFailures, 0)
    assert.ok(restored.nextRunAt && restored.nextRunAt > Date.now())
    process.stdout.write('recovered')
  }
} finally {
  for (const dispose of disposers) await dispose()
}
