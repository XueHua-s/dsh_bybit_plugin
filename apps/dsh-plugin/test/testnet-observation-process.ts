import assert from 'node:assert/strict'
import { dirname, join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { apply } from '../dist/index.js'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.ts'

const [origin, socketPath, sessionId, mode] = process.argv.slice(2)
assert.ok(
  origin &&
    socketPath &&
    sessionId &&
    (mode === 'open' ||
      mode === 'freeze' ||
      mode === 'strategy' ||
      mode === 'strategy-frozen' ||
      mode === 'strategy-abstain' ||
      mode === 'recovered'),
)
const frozen = mode === 'freeze' || mode === 'strategy-frozen'
const abstain = mode === 'strategy-abstain'
const strategy = mode === 'strategy' || mode === 'strategy-frozen' || mode === 'recovered' || abstain
const tools = new Map<string, ToolDefinition>()
const routes = new Map<string, (request: Request) => Response | Promise<Response>>()
const disposers: Array<() => void | Promise<void>> = []
let agentCreates = 0
const effect: PluginContext['effect'] = (callback) => {
  const cleanup = callback()
  if (typeof cleanup === 'function') disposers.unshift(cleanup)
}

try {
  const context: PluginContext = {
    credentials: { resolve: async () => undefined },
    systemPrompt: { section() {} },
    tools: {
      register: (value) => {
        tools.set(value.name, value)
      },
    },
    effect,
    inject(dependencies, callback) {
      callback({
        effect,
        connection: {
          fetch: {
            register: (route) => {
              routes.set(route.path, route.fetch)
            },
          },
        },
        ...(dependencies.includes('agents')
          ? {
              agents: {
                async create() {
                  agentCreates++
                  return { agent: { followup() {}, cancel() {}, async whenIdle() {} }, async dispose() {} }
                },
              },
              agentDefaultModel: { currentSelection: () => ({ provider: 'fixture', model: 'fixture' }) },
            }
          : {}),
      })
    },
  }
  apply(context, {
    env: 'testnet',
    testnetStatusBaseUrl: origin,
    testnetObservationSocket: socketPath,
    testnetSessionId: sessionId,
    engineBaseUrl: origin,
    aiBackgroundLoopEnabled: true,
    credentialsFile: join(dirname(socketPath), 'unused-credentials.json'),
    stateFile: join(dirname(socketPath), `observation-${mode}.json`),
  })
  const tool = tools.get('quant_get_testnet_observation')
  assert.ok(tool)
  assertObservation(await tool.execute({}, {}))
  if (strategy) {
    const planner = tools.get('quant_get_testnet_strategy_plan')
    assert.ok(planner)
    const result = await planner.execute({ symbols: ['BTCUSDT'] }, {})
    assert.ok(result !== null && typeof result === 'object' && 'ok' in result && result.ok === !frozen)
    const selector = tools.get('quant_select_strategy')
    assert.ok(selector)
    assert.deepEqual(await selector.execute({ symbol: 'BTCUSDT', strategy_id: 'proposed' }, {}), {
      ok: false,
      code: 'invalid_arguments',
    })
    const advisory = await selector.execute({ symbol: 'BTCUSDT' }, {})
    if (frozen) assert.deepEqual(advisory, { ok: false, code: 'unavailable' })
    else {
      assert.ok(
        advisory !== null &&
          typeof advisory === 'object' &&
          'ok' in advisory &&
          advisory.ok === true &&
          'data' in advisory,
      )
      assert.ok(advisory.data !== null && typeof advisory.data === 'object')
      assert.equal('strategyId' in advisory.data && advisory.data.strategyId, abstain ? null : 'sma_cross')
      assert.equal(
        'outcome' in advisory.data && advisory.data.outcome,
        abstain ? 'abstain' : mode === 'recovered' ? 'retained' : 'selected',
      )
      if (abstain) {
        assert.equal('regime' in advisory.data && advisory.data.regime, 'abnormal_liquidity')
        assert.equal('reason' in advisory.data && advisory.data.reason, 'regime_wide_spread')
        const schema = JSON.stringify(selector.output.schema)
        assert.ok(schema.includes('"abnormal_liquidity"') && schema.includes('"regime_wide_spread"'))
      }
      assert.equal('advisory' in advisory.data && advisory.data.advisory, true)
      assert.equal('signal_exposure' in advisory.data || 'changes' in advisory.data, false)
    }
    if (frozen) assert.ok('code' in result && result.code === 'unavailable')
    else {
      assert.ok('data' in result && result.data !== null && typeof result.data === 'object')
      assert.ok('gross_exposure' in result.data && result.data.gross_exposure === (abstain ? 0 : 0.1))
    }
  } else {
    for (const [name, field] of [
      ['quant_get_portfolio', 'equity_usdt'],
      ['quant_get_positions', 'positions'],
      ['quant_get_orders', 'orders'],
    ] as const) {
      const view = await tools.get(name)!.execute({ environment: 'testnet' }, {})
      assert.ok(view !== null && typeof view === 'object' && 'ok' in view && view.ok === true && 'data' in view)
      const data = view.data
      assert.ok(data !== null && typeof data === 'object' && field in data)
      assert.ok('environment' in data && data.environment === 'testnet')
      assert.ok('session_id' in data && data.session_id === sessionId)
      assert.ok('source' in data && data.source === 'testnet_reconciliation')
      assert.ok(!('wallet' in data) && !('account_id' in data))
    }
    const order = await tool.execute({ request_id: 'sandbox-ioc-1' }, {})
    assert.ok(order !== null && typeof order === 'object' && 'ok' in order && order.ok === true && 'data' in order)
    assert.ok(
      order.data !== null && typeof order.data === 'object' && 'state' in order.data && order.data.state === 'filled',
    )
  }
  const panel = routes.get('/api/bybit-quant')
  assert.ok(panel)
  const response = await panel(new Request('http://localhost/api/bybit-quant?view=testnet'))
  assert.equal(response.status, 200)
  assertObservation(await response.json())
  if (!strategy) {
    const ledger = await panel(new Request('http://localhost/api/bybit-quant?view=trading-book&environment=mainnet'))
    assert.equal(ledger.headers.get('cache-control'), 'no-store')
    const book = await ledger.json()
    assert.equal(book.ok, true)
    assert.equal(book.data.environment, 'testnet')
    assert.equal(book.data.account_equity_usd, '100')
    assert.equal(book.data.realized_pnl_usdt, '-0.125')
    assert.equal(book.data.recent_fills.length, 1)
    assert.equal(book.data.recent_fills[0].symbol, 'BTCUSDT')
    assert.equal(book.data.recent_fills[0].quantity, '0.001')
    const riskPanel = routes.get('/api/bybit-quant/risk')
    assert.ok(riskPanel)
    assert.equal(
      (await riskPanel(new Request('http://localhost/api/bybit-quant/risk?environment=mainnet'))).status,
      422,
    )
    const riskRead = async () => {
      const response = await riskPanel(new Request('http://localhost/api/bybit-quant/risk'))
      assert.equal(response.headers.get('cache-control'), 'no-store')
      return response.json()
    }
    const riskDeadline = performance.now() + 2_000
    let risk = await riskRead()
    while (!risk.native?.exposure && performance.now() < riskDeadline) {
      await delay(25)
      risk = await riskRead()
    }
    assert.equal(risk.environment, 'testnet')
    assert.ok(risk.native?.exposure, 'settled Testnet exposure was unavailable')
    assert.equal(risk.native.session_id, sessionId)
    assert.equal(risk.native.limits.max_position_usdt, '12')
    assert.equal(risk.native.exposure.position_count, book.data.positions.length)
    assert.equal(
      risk.native.events.some(
        (event: unknown) =>
          event !== null && typeof event === 'object' && 'code' in event && event.code === 'freeze_new',
      ),
      frozen,
    )
    if (frozen) {
      const history = routes.get('/api/bybit-quant/venue-history')
      assert.ok(history)
      const end = Date.now()
      const url = `http://localhost/api/bybit-quant/venue-history?kind=fills&start_ms=${end - 1000}&end_ms=${end}`
      const historyResponse = await history(new Request(url))
      assert.equal(historyResponse.headers.get('cache-control'), 'no-store')
      const page = await historyResponse.json()
      assert.equal(page.ok, true)
      assert.equal(page.data.session_id, sessionId)
      assert.equal(page.data.rows[0].trade_id, 'history-fill')
      assert.equal((await history(new Request(`${url}&environment=mainnet`))).status, 422)
    }
  }
  const expected = frozen ? 'testnet_entry_gate_closed' : 'agent_turn_completed_without_simulated_decision_receipt'
  const deadline = performance.now() + 3000
  while (true) {
    const health = await panel(new Request('http://localhost/api/bybit-quant?view=health'))
    const value: unknown = await health.json()
    if (
      value !== null &&
      typeof value === 'object' &&
      'backgroundLoopReason' in value &&
      value.backgroundLoopReason === expected
    )
      break
    assert.ok(performance.now() < deadline, 'built Host did not observe the native scheduling fence')
    await delay(20)
  }
  assert.equal(agentCreates, frozen ? 0 : 1)
  process.stdout.write('built_host_testnet_observation_ok\n')
} finally {
  for (const dispose of disposers) await dispose()
}

function assertObservation(value: unknown) {
  assert.ok(value !== null && typeof value === 'object' && 'ok' in value && value.ok === true && 'data' in value)
  assert.ok(value.data !== null && typeof value.data === 'object')
  assert.ok('environment' in value.data && value.data.environment === 'testnet')
  assert.ok('entry_mode' in value.data && value.data.entry_mode === (frozen ? 'freeze' : 'open'))
  assert.ok('scheduling_allowed' in value.data && value.data.scheduling_allowed === !frozen)
  if (strategy) assert.deepEqual('strategy_symbols' in value.data && value.data.strategy_symbols, ['BTCUSDT'])
  if (mode === 'recovered') {
    assert.ok('native_restart_count' in value.data && value.data.native_restart_count === 1)
    assert.ok('native_acceptance_latency_ms' in value.data && value.data.native_acceptance_latency_ms === null)
    assert.ok('strategy_grant_active' in value.data && value.data.strategy_grant_active === false)
  }
  if (!strategy) {
    assert.ok(
      'native_acceptance_latency_ms' in value.data &&
        typeof value.data.native_acceptance_latency_ms === 'number' &&
        Number.isFinite(value.data.native_acceptance_latency_ms) &&
        value.data.native_acceptance_latency_ms >= 0,
    )
  }
  assert.ok(!('capability' in value.data))
}
