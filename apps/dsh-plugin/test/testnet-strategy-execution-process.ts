import assert from 'node:assert/strict'
import { dirname, join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { apply } from '../dist/index.js'
import type { AgentServices } from '../src/lib/ai-scheduler.ts'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.ts'

const [origin, observation, proposal, session] = process.argv.slice(2)
assert.ok(origin && observation && proposal && session)
const tools = new Map<string, ToolDefinition>()
const disposers: Array<() => void | Promise<void>> = []
const effect: PluginContext['effect'] = (factory) => {
  const cleanup = factory()
  if (typeof cleanup === 'function') disposers.unshift(cleanup)
}
let completed: Promise<string> | undefined

const services: AgentServices = {
  agents: {
    async create({ sessionId, signal, setup }) {
      setup({
        tools: {
          restrict({ allow }) {
            assert.ok(allow.includes('quant_request_testnet_strategy'))
            assert.ok(!allow.includes('quant_decide_background') && !allow.includes('bybit_trade'))
          },
        },
        systemPrompt: {
          section({ text }) {
            assert.ok(text.includes(sessionId) && text.includes('native command state'))
            assert.ok(text.includes('strategy_position_actions') && text.includes('reverse_entry'))
          },
        },
      })
      return {
        agent: {
          followup() {
            completed = submitInCycle(sessionId, signal)
          },
          cancel() {},
          async whenIdle() {
            await completed
          },
        },
        async dispose() {},
      }
    },
  },
  agentDefaultModel: { currentSelection: () => ({ provider: 'fixture', model: 'fixture' }) },
}

async function submitInCycle(cycleId: string, signal?: AbortSignal): Promise<string> {
  const plan = tools.get('quant_get_testnet_strategy_plan')
  const request = tools.get('quant_request_testnet_strategy')
  assert.ok(plan && request)
  const options = signal === undefined ? {} : { signal }
  const preview = await plan.execute({ symbols: ['BTCUSDT'] }, options)
  assert.ok(
    preview !== null && typeof preview === 'object' && 'ok' in preview && preview.ok === true,
    `Testnet strategy preview refused: ${JSON.stringify(preview)}`,
  )
  const result = await request.execute({ symbols: ['BTCUSDT'], cycleId }, options)
  if (result === null || typeof result !== 'object' || !('ok' in result) || result.ok !== true) {
    const observation = await tools.get('quant_get_testnet_observation')?.execute({}, {})
    assert.fail(JSON.stringify({ result, observation }))
  }
  assert.ok(
    'data' in result &&
      result.data !== null &&
      typeof result.data === 'object' &&
      'request_id' in result.data &&
      result.data.request_id === cycleId,
  )
  return cycleId
}

try {
  const context: PluginContext = {
    credentials: { resolve: async () => undefined },
    systemPrompt: { section() {} },
    tools: {
      register: (tool) => {
        tools.set(tool.name, tool)
      },
    },
    effect,
    inject(dependencies, callback) {
      callback({
        effect,
        connection: { fetch: { register() {} } },
        ...(dependencies.includes('agents') ? services : {}),
      })
    },
  }
  apply(context, {
    env: 'testnet',
    testnetStatusBaseUrl: origin,
    testnetObservationSocket: observation,
    testnetProposalSocket: proposal,
    testnetSessionId: session,
    aiBackgroundLoopEnabled: true,
    credentialsFile: join(dirname(observation), 'unused-credentials.json'),
    stateFile: join(dirname(observation), 'unused-state.json'),
  })
  const request = tools.get('quant_request_testnet_strategy')
  assert.ok(request)
  assert.deepEqual(await request.execute({ symbols: ['BTCUSDT'], cycleId: 'wrong-cycle' }, {}), {
    ok: false,
    code: 'testnet_cycle_not_authorized',
  })
  const deadline = performance.now() + 4500
  while (completed === undefined) {
    assert.ok(performance.now() < deadline, 'authorized Testnet Agent did not start')
    await delay(25)
  }
  process.stdout.write(`${await completed}\n`)
} finally {
  for (const dispose of disposers) await dispose()
}
