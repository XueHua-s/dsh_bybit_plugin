import assert from 'node:assert/strict'
import { dirname, join } from 'node:path'
import { setTimeout as pause } from 'node:timers/promises'
import { apply } from '../dist/index.js'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.ts'

const [origin, socketPath, sessionId] = process.argv.slice(2)
assert.ok(origin && socketPath && sessionId)
const tools = new Map<string, ToolDefinition>()
const routes = new Map<string, (request: Request) => Response | Promise<Response>>()
const disposers: Array<() => void | Promise<void>> = []
const effect: PluginContext['effect'] = (factory) => {
  const close = factory()
  if (close) disposers.unshift(close)
}
const ctx: PluginContext = {
  systemPrompt: { section() {} },
  credentials: {
    async resolve() {
      throw new Error('observer must use the local capability')
    },
  },
  tools: {
    register: (definition) => {
      tools.set(definition.name, definition)
    },
  },
  effect,
  inject: (_, use) =>
    use({
      effect,
      connection: {
        fetch: {
          register: (route) => {
            routes.set(route.path, route.fetch)
          },
        },
      },
    }),
}
const settings = {
  mainnetStatusBaseUrl: origin,
  mainnetObservationSocket: socketPath,
  mainnetSessionId: sessionId,
  credentialsFile: join(dirname(socketPath), 'unused-credentials.json'),
  stateFile: join(dirname(socketPath), 'unused-state.json'),
}

try {
  const args = { environment: 'mainnet' }
  apply(ctx, { ...settings, env: 'testnet' })
  assert.deepEqual(await tools.get('quant_get_portfolio')!.execute(args, {}), {
    ok: false,
    code: 'environment_mismatch',
  })
  const testnetProfileRoute = routes.get('/api/bybit-quant')!
  const incorrectProfile = await testnetProfileRoute(
    new Request('http://localhost/api/bybit-quant?view=trading-book&environment=mainnet'),
  )
  assert.deepEqual(await incorrectProfile.json(), { ok: false, code: 'testnet_observation_disabled' })

  apply(ctx, { ...settings, env: 'live' })
  for (const [name, field, expected] of [
    ['quant_get_portfolio', 'equity_usdt', '25'],
    ['quant_get_positions', 'positions', []],
    ['quant_get_orders', 'orders', []],
  ] as const) {
    const output = (await tools.get(name)!.execute(args, {})) as { ok: boolean; data: Record<string, unknown> }
    assert.equal(output.ok, true, `${name}: ${JSON.stringify(output)}`)
    assert.equal(output.data.environment, 'mainnet')
    assert.equal(output.data.session_id, sessionId)
    assert.equal(output.data.protected, true)
    assert.equal(output.data.reconciliation_complete, true)
    assert.deepEqual(output.data[field], expected)
  }
  assert.deepEqual(await tools.get('quant_start_paper_trading')!.execute(args, {}), {
    ok: false,
    code: 'invalid_arguments',
  })
  assert.deepEqual(await tools.get('quant_stop_trading')!.execute(args, {}), {
    ok: false,
    code: 'mainnet_control_disabled',
  })
  assert.deepEqual(await tools.get('quant_emergency_stop')!.execute(args, {}), {
    ok: false,
    code: 'mainnet_control_disabled',
  })
  assert.deepEqual(await tools.get('quant_enable_live_trading')!.execute({ ...args, duration_seconds: 10 }, {}), {
    ok: false,
    code: 'mainnet_control_disabled',
  })
  const route = routes.get('/api/bybit-quant')
  assert.ok(route)
  const deadline = performance.now() + 2_000
  for (;;) {
    const response = await route(new Request('http://localhost/api/bybit-quant?view=mainnet'))
    assert.equal(response.headers.get('cache-control'), 'no-store')
    const status = await response.json()
    assert.equal(status.ok, true, JSON.stringify(status))
    assert.equal(status.data.protected, true)
    assert.equal(status.data.order_submission_allowed, false)
    assert.deepEqual(status.data.strategy_activity, { queue_depth: 0, risk_vetoes: 0, latest: null })
    if (status.data.reconciliation_complete === true) break
    // A revision may commit before the owner finishes processing it. The status
    // stays protected during that handoff and must return to complete afterward.
    assert.ok(performance.now() < deadline, 'protected Mainnet observation did not settle')
    await pause(20)
  }
  const ledger = await route(
    new Request('http://localhost/api/bybit-quant?view=trading-book&environment=testnet&symbol=ETHUSDT'),
  )
  assert.equal(ledger.headers.get('cache-control'), 'no-store')
  const book = await ledger.json()
  assert.equal(book.ok, true)
  assert.equal(book.data.environment, 'mainnet')
  assert.equal(book.data.session_id, sessionId)
  assert.equal(book.data.account_equity_usd, '25')
  assert.equal(book.data.ledger_balance_usdt, '25')
  assert.equal(book.data.realized_pnl_usdt, '0.125')
  assert.deepEqual(book.data.recent_fills, [])
  assert.ok(!Object.hasOwn(book.data, 'wallet') && !Object.hasOwn(book.data, 'capability'))
  const riskRoute = routes.get('/api/bybit-quant/risk')
  assert.ok(riskRoute)
  const risk = await (await riskRoute(new Request('http://localhost/api/bybit-quant/risk'))).json()
  assert.equal(risk.environment, 'mainnet')
  assert.equal(risk.native.session_id, sessionId)
  assert.equal(risk.native.protected, true)
  assert.equal(risk.native.exposure.gross_position_usdt, '0')
  const historyRoute = routes.get('/api/bybit-quant/venue-history')
  assert.ok(historyRoute)
  const end = Date.now()
  const history = await (
    await historyRoute(
      new Request(`http://localhost/api/bybit-quant/venue-history?kind=fills&start_ms=${end - 1000}&end_ms=${end}`),
    )
  ).json()
  assert.equal(history.ok, true)
  assert.equal(history.data.environment, 'mainnet')
  assert.equal(history.data.session_id, sessionId)
  assert.equal(history.data.rows[0].trade_id, 'history-fill')
  process.stdout.write('built_host_mainnet_observation_ok\n')
} finally {
  for (const dispose of disposers) await dispose()
}
