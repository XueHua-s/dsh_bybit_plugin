import assert from 'node:assert/strict'
import { dirname, join } from 'node:path'
import { apply } from '../dist/index.js'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.ts'

const [origin, socketPath, sessionId, requestId, requestKind] = process.argv.slice(2)
assert.ok(origin && socketPath && sessionId)
const tools = new Map<string, ToolDefinition>()
const routes = new Map<string, (request: Request) => Response | Promise<Response>>()
const disposers: Array<() => void | Promise<void>> = []
const effect: PluginContext['effect'] = (callback) => {
  const cleanup = callback()
  if (typeof cleanup === 'function') disposers.unshift(cleanup)
}

const mount = (env: 'demo' | 'testnet') => {
  const context: PluginContext = {
    credentials: {
      resolve: async () => {
        throw new Error('unexpected exchange credential lookup')
      },
    },
    systemPrompt: { section() {} },
    tools: {
      register: (value) => {
        tools.set(value.name, value)
      },
    },
    effect,
    inject(dependencies, callback) {
      if (dependencies.includes('agents')) return
      callback({
        effect,
        connection: {
          fetch: {
            register: (route) => {
              routes.set(route.path, route.fetch)
            },
          },
        },
      })
    },
  }
  apply(context, {
    env,
    demoStatusBaseUrl: origin,
    demoObservationSocket: socketPath,
    demoSessionId: sessionId,
    credentialsFile: join(dirname(socketPath), 'unused-credentials.json'),
    stateFile: join(dirname(socketPath), 'unused-state.json'),
  })
}

async function dispose() {
  for (const cleanup of disposers.splice(0)) await cleanup()
}

async function verifyAccountView() {
  const panel = routes.get('/api/bybit-quant')
  assert.ok(panel)
  const status = await panel(new Request('http://localhost/api/bybit-quant?view=demo'))
  assert.equal(status.headers.get('cache-control'), 'no-store')
  assert.equal((await status.json()).data.ready, true)
  const response = await panel(new Request('http://localhost/api/bybit-quant?view=trading-book&environment=mainnet'))
  assert.equal(response.headers.get('cache-control'), 'no-store')
  const book = await response.json()
  assert.equal(book.ok, true)
  assert.equal(book.data.environment, 'demo')
  assert.equal(book.data.source, 'demo_reconciliation')
  assert.equal(book.data.account_equity_usd, '100')
  const orders = book.data.orders as Array<Record<string, unknown>>
  const ordinary = orders.find((row) => row.order_id === 'venue-outside-order')
  const stop = orders.find((row) => row.order_id === 'venue-outside-stop')
  assert.ok(ordinary && stop)
  assert.equal(ordinary.trigger_price, undefined)
  assert.equal(stop.state, 'conditional')
  assert.equal(stop.trigger_price, '48000.25')
  assert.equal(stop.trigger_basis, 'MarkPrice')
  assert.equal(stop.trigger_direction, 'fall')
  assert.equal(stop.stop_order_type, 'StopLoss')
  assert.equal(book.data.positions[0].quantity, '0.002')
  assert.equal(book.data.positions[0].average_entry_price, '49500.25')
  for (const [name, field] of [
    ['quant_get_portfolio', 'equity_usdt'],
    ['quant_get_positions', 'positions'],
    ['quant_get_orders', 'orders'],
  ] as const) {
    const tool = tools.get(name)
    assert.ok(tool)
    const view = await tool.execute({ environment: 'demo' }, {})
    assert.ok(view !== null && typeof view === 'object' && 'ok' in view && view.ok === true && 'data' in view)
    const data = view.data
    assert.ok(data !== null && typeof data === 'object' && field in data)
    assert.ok('session_id' in data && data.session_id === sessionId)
    assert.ok('protected' in data && data.protected === true)
  }
  assert.deepEqual(await tools.get('quant_stop_trading')?.execute({ environment: 'demo' }, {}), {
    ok: false,
    code: 'demo_control_disabled',
  })
  assert.deepEqual(await tools.get('quant_get_demo_order')?.execute({ request_id: 'unknown-fixture' }, {}), {
    ok: false,
    code: 'not_found',
  })
}

try {
  mount('demo')
  if (requestId === undefined) await verifyAccountView()
  else {
    const cancellation = requestKind === 'cancellation'
    const tool = tools.get(cancellation ? 'quant_get_demo_cancellation' : 'quant_get_demo_order')
    assert.ok(tool)
    const result = await tool.execute({ request_id: requestId }, {})
    assert.ok(result !== null && typeof result === 'object' && 'ok' in result && result.ok === true && 'data' in result)
    const data = result.data
    assert.ok(data !== null && typeof data === 'object' && 'environment' in data && data.environment === 'demo')
    assert.ok(
      'request_id' in data &&
        data.request_id === requestId &&
        'state' in data &&
        data.state === (cancellation ? 'cancelled' : 'filled'),
    )
    assert.ok('cumulative_filled' in data && data.cumulative_filled === (cancellation ? '0' : '0.001'))
  }
  await dispose()

  mount('testnet')
  assert.deepEqual(await tools.get('quant_get_portfolio')?.execute({ environment: 'demo' }, {}), {
    ok: false,
    code: 'environment_mismatch',
  })
  const otherPanel = routes.get('/api/bybit-quant')
  assert.ok(otherPanel)
  const denied = await otherPanel(new Request('http://localhost/api/bybit-quant?view=demo'))
  assert.deepEqual(await denied.json(), { ok: false, code: 'environment_mismatch' })
  assert.deepEqual(await tools.get('quant_get_demo_order')?.execute({ request_id: 'unknown-fixture' }, {}), {
    ok: false,
    code: 'environment_mismatch',
  })
  assert.deepEqual(await tools.get('quant_get_demo_cancellation')?.execute({ request_id: 'unknown-fixture' }, {}), {
    ok: false,
    code: 'environment_mismatch',
  })
} finally {
  await dispose()
}
