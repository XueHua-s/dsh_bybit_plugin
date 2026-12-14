import assert from 'node:assert/strict'
import { dirname, join } from 'node:path'
import { apply } from '../dist/index.js'
import type { PluginContext } from '../src/host-runtime.ts'
import { STRATEGY_CENTER_PATH, type StrategyPerformanceView } from '../src/strategy-center-contract.ts'

const [origin, observation, session, start, end, openingRequest] = process.argv.slice(2)
assert.ok(origin && observation && session && start && end && openingRequest)
const routes = new Map<string, (request: Request) => Promise<Response> | Response>()
const disposers: Array<() => void | Promise<void>> = []
const effect: PluginContext['effect'] = (factory) => {
  const cleanup = factory()
  if (typeof cleanup === 'function') disposers.unshift(cleanup)
}

const ctx: PluginContext = {
  credentials: { resolve: async () => undefined },
  systemPrompt: { section() {} },
  tools: { register() {} },
  effect,
  inject(_dependencies, callback) {
    callback({
      effect,
      connection: {
        fetch: {
          register(route) {
            routes.set(route.path, route.fetch)
          },
        },
      },
    })
  },
}

try {
  apply(ctx, {
    env: 'testnet',
    testnetStatusBaseUrl: origin,
    testnetObservationSocket: observation,
    testnetSessionId: session,
    credentialsFile: join(dirname(observation), 'unused-credentials.json'),
    stateFile: join(dirname(observation), 'unused-state.json'),
  })
  const route = routes.get(STRATEGY_CENTER_PATH)
  assert.ok(route)
  const params = new URLSearchParams({ performance_symbol: 'BTCUSDT', start_ms: start, end_ms: end })
  const path = `http://localhost${STRATEGY_CENTER_PATH}?${params}`
  assert.equal((await route(new Request(`${path}&start_ms=${start}`))).status, 422)
  const response = await route(new Request(path))
  assert.equal(response.status, 200)
  assert.equal(response.headers.get('cache-control'), 'no-store')
  const view: StrategyPerformanceView = await response.json()
  assert.equal(view.view, 'performance')
  assert.ok(view.performance.ok)
  const [closed] = view.performance.data.closed_positions
  assert.equal(closed?.opening_request_id, openingRequest)
  assert.equal(closed?.funding_usdt, '-0.004')
  assert.ok(closed?.sampled_drawdown_usdt && closed.mark_samples > 0)
  process.stdout.write('testnet_strategy_performance_host_ok\n')
} finally {
  for (const dispose of disposers) await dispose()
}
