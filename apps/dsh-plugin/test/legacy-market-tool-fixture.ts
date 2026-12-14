/** All transport responses and credentials here are synthetic; no network is allowed. */
import assert from 'node:assert/strict'
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { apply } from '../dist/index.js'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.ts'

export const instrument = (symbol: string, category: string) => ({
  symbol,
  status: 'Trading',
  baseCoin: symbol.replace(/USDT$|USDC$/u, ''),
  quoteCoin: symbol.endsWith('USDC') ? 'USDC' : 'USDT',
  ...(category === 'spot' ? {} : { contractType: 'LinearPerpetual' }),
  lotSizeFilter:
    category === 'spot'
      ? { basePrecision: '0.001', minOrderQty: '0.001' }
      : { qtyStep: '0.001', minOrderQty: '0.001', minNotionalValue: '1' },
  priceFilter: { tickSize: '0.01' },
})
export const ticker = (symbol: string) => ({
  symbol,
  lastPrice: '100',
  price24hPcnt: '0.01',
  highPrice24h: '102',
  lowPrice24h: '98',
  volume24h: '10000',
  turnover24h: '2000000',
  bid1Price: '99.99',
  ask1Price: '100.01',
})

export function legacyToolFixture(environment: 'testnet' | 'demo' | 'live' = 'testnet') {
  const directory = mkdtempSync(join(tmpdir(), 'bq-legacy-tools-'))
  const stateFile = join(directory, 'state.json')
  const tools = new Map<string, ToolDefinition>()
  const disposers: Array<() => void | Promise<void>> = []
  const originalFetch = globalThis.fetch
  let calls = 0
  let credentialReads = 0
  let shortHistory = false
  let empty = false
  let unavailable = false
  const now = 1796284800000
  const symbols = ['BTCUSDT', 'AAPLUSDT', '1000PEPEUSDT', 'ETHUSDC']
  const context: PluginContext = {
    tools: {
      register(tool) {
        tools.set(tool.name, tool)
      },
    },
    systemPrompt: { section() {} },
    effect(factory) {
      const cleanup = factory()
      if (cleanup) disposers.push(cleanup)
    },
    inject() {},
    credentials: {
      async resolve(name) {
        credentialReads++
        assert.ok(['BQ_LEGACY_TEST_KEY', 'BQ_LEGACY_TEST_SECRET'].includes(name))
        return { value: 'synthetic-contract-fixture-only' }
      },
    },
  }
  globalThis.fetch = async (input, init) => {
    calls++
    const url = new URL(input instanceof Request ? input.url : input)
    const signed = new Headers(init?.headers).has('X-BAPI-SIGN')
    assert.equal(url.origin, signed ? 'https://api-testnet.bybit.com' : 'https://api.bybit.com')
    assert.equal(init?.method, 'GET', 'compatibility tools must never send an exchange mutation')
    if (unavailable) throw new Error('synthetic-read-unavailable')
    const symbol = url.searchParams.get('symbol') ?? 'BTCUSDT'
    const category = url.searchParams.get('category') ?? 'linear'
    let result: unknown
    if (url.pathname === '/v5/market/tickers')
      result = { list: (url.searchParams.has('symbol') ? [symbol] : symbols).map(ticker) }
    else if (url.pathname === '/v5/market/instruments-info')
      result = { list: (url.searchParams.has('symbol') ? [symbol] : symbols).map((item) => instrument(item, category)) }
    else if (url.pathname === '/v5/market/kline') {
      const count = empty ? 0 : shortHistory ? 50 : Number(url.searchParams.get('limit') ?? 120)
      result = {
        list: Array.from({ length: count }, (_, index) => {
          const price = 100 + Math.sin(index / 7) * 4
          return [
            String(now - (count - index) * 3600000),
            String(price),
            String(price + 1),
            String(price - 1),
            String(price),
            '10',
          ]
        }).toReversed(),
      }
    } else if (url.pathname === '/v5/market/orderbook') result = { ts: now, b: [['99.99', '1']], a: [['100.01', '2']] }
    else if (url.pathname === '/v5/market/funding/history')
      result = { list: empty ? [] : [{ symbol, fundingRate: '-0.0001', fundingRateTimestamp: String(now) }] }
    else if (url.pathname === '/v5/position/list') {
      assert.ok(new Headers(init.headers).has('X-BAPI-SIGN'))
      result = {
        category: 'linear',
        list: [
          {
            symbol,
            positionIdx: 0,
            size: '0.01',
            side: 'Buy',
            avgPrice: '100',
            markPrice: '100',
            unrealisedPnl: '0',
            leverage: '1',
          },
        ],
        nextPageCursor: '',
      }
    } else throw new Error('unexpected synthetic endpoint')
    return Response.json({ retCode: 0, result })
  }
  function setup(aiSymbols: string[] = []) {
    tools.clear()
    apply(context, {
      env: environment,
      marketEndpoint: 'https://api-testnet.bybit.com',
      apiKeyEnv: 'BQ_LEGACY_TEST_KEY',
      apiSecretEnv: 'BQ_LEGACY_TEST_SECRET',
      stateFile,
      credentialsFile: join(directory, 'absent.json'),
      aiEnabled: false,
      aiSymbols,
      paperBalanceUsd: 1000,
      maxOrderNotionalUsd: 200,
    })
  }
  setup()
  return {
    tools,
    stateFile,
    setup,
    counts: () => ({ calls, credentialReads }),
    bytes: () => (existsSync(stateFile) ? readFileSync(stateFile, 'utf8') : null),
    seed(value: unknown) {
      writeFileSync(stateFile, JSON.stringify(value), { mode: 0o600 })
    },
    mode(options: { short?: boolean; empty?: boolean; unavailable?: boolean }) {
      shortHistory = options.short ?? false
      empty = options.empty ?? false
      unavailable = options.unavailable ?? false
    },
    async close() {
      globalThis.fetch = originalFetch
      for (const dispose of disposers.toReversed()) await dispose()
      rmSync(directory, { recursive: true, force: true })
    },
  }
}
