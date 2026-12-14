import assert from 'node:assert/strict'
import { mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { apply } from '../dist/index.js'
import type { Env } from '../src/lib/bybit-types.js'
import type { PluginContext } from '../src/host-runtime.ts'

type WebContext = Parameters<Parameters<PluginContext['inject']>[1]>[0]
type Route = Parameters<WebContext['connection']['fetch']['register']>[0]

const directory = mkdtempSync(join(tmpdir(), 'dsh-instrument-panel-'))
const state = join(directory, 'state.json')
const original = JSON.stringify({
  version: 1,
  paper: { balance: 997 },
  watchlist: ['BTCUSDT'],
  ai: { fixture: 'journal' },
})
writeFileSync(state, original)
const cataloguePath = '/api/bybit-quant/instruments'
const watchlistPath = `${cataloguePath}/watchlist`
const savePath = `${watchlistPath}/save`
const seen: URL[] = []
const releases: Array<() => void | Promise<void>> = []
let cycle = false
const realFetch = globalThis.fetch
const linear = (symbol: string, { contractType = 'LinearPerpetual', quoteCoin = 'USDT', status = 'Trading' } = {}) => ({
  symbol,
  baseCoin: symbol.replace(/USDT(?:-[A-Z0-9]+)?$/, ''),
  quoteCoin,
  contractType,
  status,
  lotSizeFilter: { qtyStep: '0.00000001', minOrderQty: '0.01', minNotionalValue: '5' },
  priceFilter: { tickSize: '0.100' },
})
const spot = (symbol: string) => ({
  symbol,
  baseCoin: symbol.replace(/USDT$/, ''),
  quoteCoin: 'USDT',
  status: 'Trading',
  lotSizeFilter: { basePrecision: '0.0001', minOrderAmt: '0.2' },
  priceFilter: { tickSize: '0.10' },
})

globalThis.fetch = async (input, init) => {
  const url = new URL(input instanceof Request ? input.url : String(input))
  assert.equal(init?.method, 'GET')
  assert.equal(new Headers(init?.headers).get('X-BAPI-SIGN'), null)
  assert.equal(url.pathname, '/v5/market/instruments-info')
  seen.push(url)
  const category = url.searchParams.get('category')
  const cursor = url.searchParams.get('cursor')
  assert.ok(url.hostname === 'api-testnet.bybit.com' || url.hostname === 'api.bybit.com')
  if (category === 'spot') {
    assert.equal(cursor, null)
    assert.equal(url.searchParams.has('limit'), false)
    return Response.json({ retCode: 0, result: { category, list: [spot('BTCUSDT'), spot('ETHUSDT')] } })
  }
  assert.equal(category, 'linear')
  assert.equal(url.searchParams.get('limit'), '500')
  if (cycle) {
    return Response.json({
      retCode: 0,
      result: { category, nextPageCursor: cursor === 'loop-a' ? 'loop-b' : 'loop-a', list: [] },
    })
  }
  if (cursor === null) {
    const rows = Array.from({ length: 29 }, (_, index) => linear(`ALPHA${index.toString().padStart(2, '0')}USDT`))
    return Response.json({ retCode: 0, result: { category, nextPageCursor: 'tail', list: rows } })
  }
  assert.equal(cursor, 'tail')
  return Response.json({
    retCode: 0,
    result: {
      category,
      nextPageCursor: '',
      list: [
        linear('BTCUSDT'),
        linear('NEXTUSDT', { status: 'PendingOpen' }),
        linear('ETHUSDT-25DEC26', { contractType: 'LinearFutures' }),
        linear('ETHUSDC', { quoteCoin: 'USDC' }),
      ],
    },
  })
}

function fixture(env: Env) {
  const routes = new Map<string, Route>()
  const effect: PluginContext['effect'] = (factory) => {
    const release = factory()
    if (release) releases.unshift(release)
  }
  apply(
    {
      credentials: {
        resolve: async () => {
          throw new Error('The catalogue may not resolve credentials')
        },
      },
      tools: { register() {} },
      systemPrompt: { section() {} },
      effect,
      inject: (_, use) =>
        use({
          effect,
          connection: {
            fetch: {
              register(route) {
                routes.set(route.path, route)
              },
            },
          },
        }),
    },
    { env, stateFile: state, credentialsFile: join(directory, 'unused-credentials.json') },
  )
  return {
    async send(path: string, method = 'GET', body?: string, contentType = 'application/json') {
      const url = new URL(path, 'http://127.0.0.1:8765')
      const route = routes.get(url.pathname)
      assert.ok(route)
      assert.ok(route.methods.includes(method))
      const response = await route.fetch(
        new Request(url, {
          method,
          ...(body === undefined ? {} : { body, headers: { 'content-type': contentType } }),
        }),
      )
      assert.equal(response.headers.get('cache-control'), 'no-store')
      return { status: response.status, value: await response.json() }
    },
    routes,
  }
}

try {
  const testnet = fixture('testnet')
  assert.equal(testnet.routes.get(watchlistPath)!.requestBody, 'buffered')
  assert.equal(testnet.routes.get(savePath)!.requestBody, 'streaming')
  assert.equal(testnet.routes.get(cataloguePath)!.methods.includes('POST'), false)
  const initial = (await testnet.send(watchlistPath)).value
  assert.deepEqual(initial.entries, [])
  assert.equal(seen.length, 0)

  const [first, second] = await Promise.all([
    testnet.send(`${cataloguePath}?category=linear`),
    testnet.send(`${cataloguePath}?category=linear&page=1`),
  ])
  assert.equal(first.status, 200)
  assert.equal(first.value.total, 31)
  assert.equal(first.value.rows.length, 24)
  assert.equal(second.value.rows.length, 7)
  assert.equal(seen.length, 2, 'concurrent requests share one paginated download')
  const result = await testnet.send(`${cataloguePath}?category=linear&q=BTC%2FUSDT`)
  assert.equal(result.value.dataEnvironment, 'testnet')
  assert.deepEqual(
    result.value.rows.map((row: { symbol: string }) => row.symbol),
    ['BTCUSDT'],
  )
  assert.equal(result.value.rows[0].tickSize, '0.100')
  assert.equal(result.value.rows[0].qtyStep, '0.00000001')
  assert.equal((await testnet.send(`${cataloguePath}?category=linear&q=ETH`)).value.total, 0)
  assert.equal((await testnet.send(`${cataloguePath}?category=spot&q=eth`)).value.rows[0].minOrderAmount, '0.2')
  assert.equal((await testnet.send(`${cataloguePath}?category=spot&environment=live`)).status, 422)
  assert.ok(seen.every((url) => url.hostname === 'api-testnet.bybit.com'))

  const write = (
    revision: string,
    entries: readonly { category: string; symbol: string }[],
    environment: Env = 'testnet',
  ) => testnet.send(savePath, 'POST', JSON.stringify({ environment, revision, entries }))
  const mixed = [
    { category: 'linear', symbol: 'BTCUSDT' },
    { category: 'spot', symbol: 'BTCUSDT' },
  ]
  assert.equal((await write(initial.revision, [mixed[0]!, mixed[0]!])).status, 422)
  assert.equal((await write(initial.revision, mixed, 'live')).status, 409)
  assert.equal(
    (await write(initial.revision, [{ category: 'linear', symbol: 'NEXTUSDT' }])).value.code,
    'instrument_unavailable',
  )
  assert.equal((await testnet.send(savePath, 'POST', '{}', 'text/plain')).status, 415)
  assert.equal((await testnet.send(savePath, 'POST', 'a'.repeat(4097))).status, 413)
  const saved = await write(initial.revision, mixed)
  assert.equal(saved.status, 200)
  assert.deepEqual(saved.value.entries, mixed)
  assert.deepEqual(await write(initial.revision, mixed), saved, 'retry of the successful save is idempotent')
  assert.equal((await write(initial.revision, [mixed[0]!])).value.code, 'watchlist_conflict')
  assert.deepEqual((await fixture('testnet').send(watchlistPath)).value, saved.value)
  assert.deepEqual((await fixture('live').send(watchlistPath)).value.entries, [])
  symlinkSync(state, `${state}.dashboard-watchlist-live.json`)
  assert.equal((await fixture('live').send(watchlistPath)).status, 503)
  assert.equal((await write(saved.value.revision, [])).status, 200)
  assert.equal(
    readFileSync(state, 'utf8'),
    original,
    'display edits never mutate paper, strategy or AI eligibility state',
  )

  cycle = true
  assert.equal((await fixture('testnet').send(`${cataloguePath}?category=linear`)).status, 503)
  console.log(
    'ok instrument panel: bounded unsigned discovery, exact rules, watchlist validation, isolation and restart',
  )
} finally {
  for (const release of releases) await release()
  globalThis.fetch = realFetch
  rmSync(directory, { recursive: true, force: true })
}
