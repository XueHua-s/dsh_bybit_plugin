import assert from 'node:assert/strict'
import { dirname, join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { apply } from '../dist/index.js'
import type { AgentServices } from '../src/lib/ai-scheduler.ts'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.ts'
import { STRATEGY_CENTER_PATH, type StrategyExecutionView } from '../src/strategy-center-contract.ts'

const [origin, observation, proposal, session] = process.argv.slice(2)
assert.ok(origin && observation && proposal && session)
const tools = new Map<string, ToolDefinition>()
const routes = new Map<string, (request: Request) => Promise<Response> | Response>()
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
        connection: {
          fetch: {
            register(route) {
              routes.set(route.path, route.fetch)
            },
          },
        },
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
  const requestId = await completed
  const route = routes.get(STRATEGY_CENTER_PATH)
  assert.ok(route)
  const query = new URLSearchParams({ execution_request: requestId })
  const evidenceDeadline = performance.now() + 3500
  while (true) {
    const response = await route(new Request(`http://localhost${STRATEGY_CENTER_PATH}?${query}`))
    assert.equal(response.status, 200)
    assert.equal(response.headers.get('cache-control'), 'no-store')
    const view: StrategyExecutionView = await response.json()
    assert.equal(view.request_id, requestId)
    assert.ok(view.evidence.ok, JSON.stringify(view))
    const [leg] = view.evidence.data.legs
    if (leg !== undefined) {
      assert.equal(view.evidence.data.source, 'signed_reconciliation')
      assert.equal(leg.strategy.strategy_id, 'sma_cross')
      assert.equal(leg.fee_usdt, '0.006')
      assert.equal(leg.slippage_bps, '0.05000025')
      break
    }
    assert.ok(performance.now() < evidenceDeadline, 'signed strategy execution evidence was unavailable')
    await delay(50)
  }
  process.stdout.write(`${requestId}\n`)
} finally {
  for (const dispose of disposers) await dispose()
}
