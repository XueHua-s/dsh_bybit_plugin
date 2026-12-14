/** Normal built Host snapshot; all network responses and state are disposable synthetic fixtures. */
import assert from 'node:assert/strict'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { apply } from '../dist/index.js'
import type { PluginContext } from '../src/host-runtime.ts'
import { ticker } from './legacy-market-tool-fixture.ts'

const directory = mkdtempSync(join(tmpdir(), 'bq-market-source-'))
const originalFetch = globalThis.fetch
let fail = false
const origins: string[] = []
globalThis.fetch = async (input, init) => {
  const request = new Request(input, init)
  const url = new URL(request.url)
  assert.equal(request.method, 'GET')
  assert.equal(url.origin, 'https://api.bybit.com')
  assert.ok([...request.headers.keys()].every((name) => !name.startsWith('x-bapi')))
  origins.push(url.origin)
  const symbol = url.searchParams.get('symbol') ?? 'BTCUSDT'
  let result: object
  if (url.pathname === '/v5/market/tickers') result = { category: 'linear', list: [ticker(symbol)] }
  else {
    assert.equal(url.pathname, '/v5/market/kline')
    if (fail) throw new Error('synthetic_market_unavailable')
    const end = Math.floor(Date.now() / 3_600_000) * 3_600_000
    result = {
      symbol,
      list: Array.from({ length: 40 }, (_, i) => [
        String(end - (i + 1) * 3_600_000),
        '100',
        '101',
        '99',
        '100',
        '20',
        '2000',
      ]),
    }
  }
  return Response.json({ retCode: 0, result, time: Date.now() })
}

try {
  for (const env of ['testnet', 'demo', 'live'] as const) {
    const routes = new Map<string, (request: Request) => Response | Promise<Response>>()
    const disposers: Array<() => void | Promise<void>> = []
    const effect: PluginContext['effect'] = (mount) => {
      const dispose = mount()
      if (dispose !== undefined) disposers.push(dispose)
    }
    const context: PluginContext = {
      credentials: {
        async resolve() {
          return undefined
        },
      },
      systemPrompt: { section() {} },
      tools: { register() {} },
      effect,
      inject(_services, receive) {
        receive({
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
      apply(context, {
        env,
        stateFile: join(directory, env, 'state.json'),
        credentialsFile: join(directory, env, 'unused.json'),
        apiKeyEnv: 'BQ_MARKET_SOURCE_FIXTURE_UNUSED_KEY',
        apiSecretEnv: 'BQ_MARKET_SOURCE_FIXTURE_UNUSED_SECRET',
      })
      const route = routes.get('/api/bybit-quant')
      assert.ok(route)
      async function snapshot(query = 'symbol=ETHUSDT&interval=60') {
        const response = await route!(new Request(`http://127.0.0.1:3020/api/bybit-quant?${query}`))
        assert.equal(response.status, 200)
        return (await response.json()) as Record<string, unknown>
      }
      fail = false
      const fresh = await snapshot()
      assert.equal(fresh.ok, true)
      assert.equal(fresh.env, env)
      assert.equal(fresh.marketSource, 'bybit_public_mainnet', 'chart source is independent of the trading Profile')
      const before = origins.length
      const cached = await snapshot()
      assert.equal(cached.cached, true)
      assert.equal(cached.marketSource, fresh.marketSource)
      assert.equal(cached.updatedAt, fresh.updatedAt)
      assert.equal(origins.length, before, 'cached provenance belongs to the cached quote')
      fail = true
      const failed = await snapshot('symbol=BTCUSDT&interval=15')
      assert.equal(failed.ok, false)
      assert.equal(failed.env, env)
      assert.equal(failed.ticker, undefined)
      assert.equal(failed.marketSource, undefined, 'a failed read cannot claim an observed source')
    } finally {
      for (const dispose of disposers.reverse()) await dispose()
    }
  }
  console.log(
    'ok Host market provenance: three trading Profiles retain public Mainnet routes; fresh/cache/failure, no account or signed request',
  )
} finally {
  globalThis.fetch = originalFetch
  rmSync(directory, { recursive: true, force: true })
}
