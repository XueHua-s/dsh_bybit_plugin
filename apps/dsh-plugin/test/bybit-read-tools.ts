import assert from 'node:assert/strict'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { apply } from '../dist/index.js'
import { verifyMarketAnalysis } from './bybit-market-tool-cases.ts'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.js'

const tools = new Map<string, ToolDefinition>()
const disposers: Array<() => void | Promise<void>> = []
const temporaryHome = mkdtempSync(join(tmpdir(), 'bybit-read-tools-'))
const priorHome = process.env.DSH_HOME
const originalFetch = globalThis.fetch
const now = 1795428697000
let venue: 'demo' | 'testnet' = 'testnet'
let resolved = 0
let haveCredentials = true
let httpCalls = 0
let respond: (url: URL, signed: boolean) => unknown = () => {
  throw new Error('unexpected network')
}
let mockAssertion: unknown
const routes = new Map<string, (request: Request) => Response | Promise<Response>>()
const context: PluginContext = {
  systemPrompt: { section() {} },
  credentials: {
    async resolve(name) {
      resolved += 1
      assert.ok([`FIXTURE_${venue}_KEY`, `FIXTURE_${venue}_SECRET`].includes(name))
      return haveCredentials ? { value: 'fixture-value' } : undefined
    },
  },
  tools: {
    register(definition) {
      tools.set(definition.name, definition)
    },
  },
  effect(effect) {
    const disposer = effect()
    if (disposer !== undefined) disposers.push(disposer)
  },
  inject(dependencies, callback) {
    if (!dependencies.includes('connection')) return
    callback({
      effect: context.effect,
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

async function call(name: string, args?: Record<string, unknown>, signal?: AbortSignal) {
  const definition = tools.get(name) ?? tools.get(`bybit_${name}`)
  assert.ok(definition, name)
  assert.equal(definition.parameters.additionalProperties, false)
  const value = await definition.execute(args, signal === undefined ? {} : { signal })
  assert.equal(mockAssertion, undefined)
  assert.equal(accepts(definition.output.schema, value), true, `output schema mismatch for ${name}`)
  return value as Record<string, unknown>
}

function accepts(schema: Record<string, unknown>, value: unknown): boolean {
  if (Array.isArray(schema.oneOf)) {
    return schema.oneOf.filter((branch) => accepts(branch as Record<string, unknown>, value)).length === 1
  }
  if (schema.const !== undefined && schema.const !== value) return false
  if (Array.isArray(schema.enum) && !schema.enum.includes(value)) return false
  if (schema.type === 'null') return value === null
  if (schema.type === 'integer') return Number.isInteger(value)
  if (schema.type === 'array')
    return Array.isArray(value) && value.every((item) => accepts(schema.items as Record<string, unknown>, item))
  if (schema.type !== 'object') return typeof value === schema.type
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return false
  const record = value as Record<string, unknown>
  const properties = schema.properties as Record<string, Record<string, unknown>>
  return (
    (schema.required as string[]).every((key) => Object.hasOwn(record, key)) &&
    Object.entries(record).every(
      ([key, item]) => Object.hasOwn(properties, key) && accepts(properties[key] ?? {}, item),
    )
  )
}

async function setup(env: typeof venue) {
  for (const dispose of disposers.splice(0)) await dispose()
  tools.clear()
  routes.clear()
  venue = env
  apply(context, {
    env,
    apiKeyEnv: `FIXTURE_${env}_KEY`,
    apiSecretEnv: `FIXTURE_${env}_SECRET`,
    stateFile: join(temporaryHome, `state-${env}.json`),
    credentialsFile: join(temporaryHome, 'none.json'),
  })
}

function envelope(result: unknown) {
  return new Response(JSON.stringify({ retCode: 0, result }))
}

globalThis.fetch = async (input, init) => {
  try {
    httpCalls += 1
    const url = new URL(input instanceof Request ? input.url : input)
    const headers = new Headers(init?.headers)
    const signed = headers.has('X-BAPI-SIGN')
    assert.equal(init?.method, 'GET')
    assert.equal(init?.redirect, 'error')
    assert.equal(headers.has('X-BAPI-API-KEY'), signed)
    assert.equal(
      url.origin,
      venue === 'testnet'
        ? 'https://api-testnet.bybit.com'
        : signed
          ? 'https://api-demo.bybit.com'
          : 'https://api.bybit.com',
    )
    assert.ok(init?.signal instanceof AbortSignal)
    const response = respond(url, signed)
    return response instanceof Response ? response : envelope(response)
  } catch (error) {
    mockAssertion = error
    throw error
  }
}

const invalid = { ok: false, code: 'invalid_arguments' }
const malformed = { ok: false, code: 'invalid_exchange_response', retCode: null }
const instrument = {
  symbol: 'BTCUSDT',
  baseCoin: 'BTC',
  quoteCoin: 'USDT',
  status: 'Trading',
  contractType: 'LinearPerpetual',
  lotSizeFilter: { qtyStep: '0.001', minOrderQty: '0.001', minNotionalValue: '5' },
  priceFilter: { tickSize: '0.10' },
}
const spotInstrument = {
  ...instrument,
  lotSizeFilter: { basePrecision: '0.000001', minOrderAmt: '5' },
}

try {
  process.env.DSH_HOME = temporaryHome
  await setup('testnet')
  assert.deepEqual(await call('test_connection', { apiSecret: 'fixture-value' }), invalid)
  assert.deepEqual(await call('test_connection', { scope: null }), invalid)
  assert.deepEqual(await call('get_account', { coin: 'USDT,USDC' }), invalid)
  assert.deepEqual(await call('list_instruments', { category: 'spot', cursor: 'test' }), invalid)
  assert.deepEqual(await call('get_market_data', { kind: 'ticker', limit: 1 }), invalid)
  assert.deepEqual(await call('get_market_data', { kind: 'orderbook', limit: 51 }), invalid)
  assert.deepEqual(await call('get_market_data', { kind: 'trades', limit: 61 }), invalid)
  assert.deepEqual(await call('get_market_data', { kind: 'funding', category: 'spot' }), invalid)
  assert.deepEqual(await call('get_market_data', { kind: 'kline', interval: 'bogus' }), invalid)
  assert.deepEqual(await call('get_market_data', { kind: 'kline', limit: '10' }), invalid)
  assert.deepEqual(await call('get_positions', { symbol: 'BTCUSDT', settleCoin: 'USDT' }), invalid)
  assert.deepEqual(await call('get_orders', { category: 'spot', settleCoin: 'USDT' }), invalid)
  assert.deepEqual(await call('get_orders', { cursor: '<script>' }), invalid)
  assert.deepEqual(await call('get_account', {}, AbortSignal.abort()), { ok: false, code: 'cancelled', retCode: null })
  assert.equal(httpCalls, 0)
  assert.equal(resolved, 0)

  for (const category of ['linear', 'spot']) {
    const trade = {
      symbol: 'BTCUSDT',
      execId: 'test_1',
      time: String(now),
      side: 'Buy',
      price: '10.01',
      size: '0.001',
      seq: '12345678900000000099',
    }
    respond = (url, signed) => {
      assert.equal(signed, false)
      assert.equal(url.pathname, '/v5/market/recent-trade')
      assert.equal(url.searchParams.get('category'), category)
      assert.equal(url.searchParams.get('limit'), '2')
      return { category, list: [trade, { ...trade, execId: 'test_2', time: String(now + 1), side: 'Sell' }] }
    }
    const query = { kind: 'trades', category, symbol: 'BTCUSDT', limit: 2 }
    const actual = await call('get_market_data', query)
    assert.equal(actual.dataEnvironment, 'testnet')
    assert.deepEqual(actual.data, {
      trades: [
        {
          executionId: 'test_2',
          timeMs: now + 1,
          takerSide: 'Sell',
          price: '10.01',
          size: '0.001',
          crossSequence: trade.seq,
        },
        {
          executionId: 'test_1',
          timeMs: now,
          takerSide: 'Buy',
          price: '10.01',
          size: '0.001',
          crossSequence: trade.seq,
        },
      ],
    })
    for (const list of [[trade, trade], [{ ...trade, symbol: 'ETHUSDT' }], [{ ...trade, side: 'unexpected' }]]) {
      respond = () => ({ category, list })
      assert.deepEqual(await call('get_market_data', query), malformed)
    }
  }
  assert.equal(resolved, 0)
  httpCalls = 0

  const settings = routes.get('/api/bybit-quant/settings')
  assert.ok(settings)
  const settingsUrl = 'http://localhost/api/bybit-quant/settings'
  const permissionsUrl = `${settingsUrl}?view=permissions`
  const configResponse = await settings(new Request(settingsUrl))
  assert.equal(configResponse.headers.get('cache-control'), 'no-store')
  const config = await configResponse.json()
  assert.equal(config.environment, 'testnet')
  assert.equal(config.automation.enabled, false)
  assert.equal(config.symbol, 'BTCUSDT')
  assert.ok(!JSON.stringify(config).includes('credential') && !JSON.stringify(config).includes('fixture-value'))
  assert.equal((await settings(new Request(`${permissionsUrl}&environment=live`))).status, 422)
  assert.equal(httpCalls, 0)
  assert.equal(resolved, 0)

  respond = (url, signed) => {
    assert.equal(signed, true)
    assert.equal(url.pathname, '/v5/user/query-api')
    return {
      readOnly: 1,
      permissions: { ContractTrade: ['Position', 'UNREVIEWED_TEXT'], Spot: ['SpotTrade'], Options: [] },
      apiKey: 'whole-credential-fixture',
      secret: 'private-value-fixture',
      note: 'untrusted-note',
      userID: 101,
    }
  }
  assert.deepEqual(await (await settings(new Request(permissionsUrl))).json(), {
    environment: 'testnet',
    status: 'verified',
    access: 'read_only',
    permissions: ['Position', 'SpotTrade'],
  })
  respond = () => ({ readOnly: '1', permissions: {} })
  assert.deepEqual(await (await settings(new Request(permissionsUrl))).json(), {
    environment: 'testnet',
    status: 'invalid_exchange_response',
  })
  haveCredentials = false
  assert.deepEqual(await (await settings(new Request(permissionsUrl))).json(), {
    environment: 'testnet',
    status: 'credentials_unavailable',
  })
  haveCredentials = true
  resolved = 0
  assert.equal(mockAssertion, undefined)

  respond = (url, signed) => {
    assert.equal(signed, false)
    assert.equal(url.pathname, '/v5/market/time')
    return { timeSecond: String(now / 1000), timeNano: String(BigInt(now) * 1_000_000n) }
  }
  assert.equal((await call('test_connection')).serverTimeMs, now)
  assert.equal((await call('test_connection')).dataEnvironment, 'testnet')
  assert.equal(resolved, 0)

  haveCredentials = false
  assert.deepEqual(await call('test_connection', { scope: 'signed' }), {
    ok: false,
    code: 'credentials_unavailable',
    retCode: null,
  })
  haveCredentials = true
  respond = (url, signed) => {
    assert.equal(signed, true)
    assert.equal(url.pathname, '/v5/account/info')
    return { marginMode: 'PORTFOLIO_MARGIN', unifiedMarginStatus: 6, note: 'untrusted' }
  }
  const connection = await call('test_connection', { scope: 'signed' })
  assert.equal(connection.marginMode, 'PORTFOLIO_MARGIN')
  assert.equal(Object.hasOwn(connection, 'note'), false)

  respond = (url, signed) => {
    assert.equal(signed, true)
    assert.equal(url.pathname, '/v5/account/wallet-balance')
    assert.equal(url.searchParams.get('accountType'), 'UNIFIED')
    assert.equal(url.searchParams.get('coin'), 'USDT')
    return {
      list: [
        {
          accountType: 'UNIFIED',
          totalEquity: '12345678.1234567891',
          totalAvailableBalance: '',
          coin: [{ coin: 'USDT', walletBalance: '0', usdValue: '0' }],
        },
      ],
    }
  }
  assert.deepEqual(await call('get_account', { coin: 'USDT' }), {
    ok: true,
    scope: 'signed',
    environment: 'testnet',
    accountType: 'UNIFIED',
    totalEquityUsd: '12345678.1234567891',
    availableUsd: null,
    coins: [{ coin: 'USDT', walletBalance: '0', usdValue: '0' }],
  })
  respond = () => ({ list: [] })
  assert.deepEqual(await call('get_account'), malformed)
  respond = () => new Response(JSON.stringify({ retCode: 10003, retMsg: 'untrusted credential diagnostic' }))
  assert.deepEqual(await call('get_account'), { ok: false, code: 'exchange_error', retCode: 10003 })
  respond = () => new Response(JSON.stringify({ retCode: 0 }), { status: 503 })
  assert.deepEqual(await call('get_account'), { ok: false, code: 'exchange_error', retCode: null })

  respond = (url, signed) => {
    assert.equal(signed, true)
    assert.equal(url.pathname, '/v5/position/list')
    assert.equal(url.searchParams.get('symbol'), 'BTCUSDT')
    assert.equal(url.searchParams.get('settleCoin'), null)
    assert.equal(url.searchParams.get('cursor'), 'before%3D')
    return {
      category: 'linear',
      nextPageCursor: 'after%3D',
      list: [
        { symbol: 'BTCUSDT', size: '0.0000', side: '' },
        {
          symbol: 'BTCUSDT',
          size: '0.01',
          side: 'Sell',
          positionIdx: 2,
          avgPrice: '90000',
          markPrice: '90100',
          unrealisedPnl: '-1',
          leverage: '',
          liqPrice: '',
        },
      ],
    }
  }
  const page = await call('get_positions', { symbol: 'BTCUSDT', cursor: 'before%3D' })
  assert.equal(page.nextCursor, 'after%3D')
  assert.deepEqual(page.positions, [
    {
      symbol: 'BTCUSDT',
      positionIdx: 2,
      size: '0.01',
      side: 'Sell',
      avgPrice: '90000',
      markPrice: '90100',
      unrealisedPnl: '-1',
      leverage: null,
      liquidationPrice: null,
      takeProfit: null,
      stopLoss: null,
    },
  ])
  respond = (url) => {
    assert.equal(url.searchParams.get('settleCoin'), 'USDT')
    return { category: 'linear', nextPageCursor: 'repeat', list: [] }
  }
  assert.deepEqual(await call('get_positions', { cursor: 'repeat' }), malformed)

  const order = {
    orderId: 'order-1',
    symbol: 'ETHUSDT',
    side: 'Buy',
    orderType: 'Limit',
    orderStatus: 'New',
    price: '2000.123456789',
    qty: '0.01',
    triggerPrice: '',
    createdTime: String(now),
  }
  respond = (url, signed) => {
    assert.equal(signed, true)
    assert.equal(url.pathname, '/v5/order/realtime')
    assert.equal(url.searchParams.get('openOnly'), '0')
    assert.equal(url.searchParams.get('baseCoin'), null)
    assert.equal(url.searchParams.get('settleCoin'), null)
    assert.equal(url.searchParams.get('symbol'), null)
    return { category: 'spot', nextPageCursor: '', list: [order] }
  }
  const orders = await call('get_orders', { category: 'spot' })
  assert.deepEqual(orders.orders, [
    {
      orderId: 'order-1',
      symbol: 'ETHUSDT',
      side: 'Buy',
      orderType: 'Limit',
      status: 'New',
      qty: '0.01',
      price: '2000.123456789',
      triggerPrice: null,
      createdTimeMs: now,
    },
  ])
  assert.equal(orders.nextCursor, null)
  respond = () => ({ category: 'spot', nextPageCursor: '', list: [{ ...order, orderStatus: 'Filled' }] })
  assert.deepEqual(await call('get_orders', { category: 'spot' }), malformed)
  respond = () => ({ category: 'spot', nextPageCursor: '', list: [order] })
  assert.deepEqual(await call('get_orders', { category: 'spot', symbol: 'BTCUSDT' }), malformed)

  respond = (url, signed) => {
    assert.equal(signed, false)
    assert.equal(url.pathname, '/v5/market/instruments-info')
    assert.equal(url.searchParams.get('limit'), '1')
    return { category: 'linear', nextPageCursor: 'next%3D', list: [instrument] }
  }
  assert.equal((await call('list_instruments', { limit: 1 })).nextCursor, 'next%3D')
  respond = (url) => {
    assert.equal(url.searchParams.get('baseCoin'), null)
    assert.equal(url.searchParams.get('limit'), null)
    return {
      category: 'spot',
      list: [
        spotInstrument,
        { ...spotInstrument, symbol: 'BTCUSDC', quoteCoin: 'USDC' },
        { ...spotInstrument, symbol: 'ETHUSDT', baseCoin: 'ETH' },
      ],
    }
  }
  const spot = await call('list_instruments', { category: 'spot', baseCoin: 'BTC', limit: 1 })
  assert.equal(spot.truncated, true)
  assert.equal(spot.returned, 1)
  assert.equal(spot.nextCursor, null)
  assert.equal((await call('list_instruments', { category: 'spot', baseCoin: 'ETH' })).returned, 1)

  const candles = [now, now - 3600000].map((time) => [
    String(time),
    '90000',
    '90500',
    '89900',
    '90234.12',
    '50',
    '4500000',
  ])
  respond = (url) => {
    assert.equal(url.pathname, '/v5/market/kline')
    assert.equal(url.searchParams.get('interval'), '60')
    assert.equal(url.searchParams.get('limit'), '2')
    return { category: 'linear', symbol: 'BTCUSDT', list: candles }
  }
  const kline = await call('get_market_data', { kind: 'kline', interval: '1h', limit: 2 })
  assert.deepEqual(
    (kline.data as { candles: Array<{ startMs: number }> }).candles.map((bar) => bar.startMs),
    [now - 3600000, now],
  )
  respond = () => ({ category: 'linear', symbol: 'BTCUSDT', list: [candles[0], candles[0]] })
  assert.deepEqual(await call('get_market_data', { kind: 'kline' }), malformed)

  respond = () => ({
    category: 'linear',
    list: [
      {
        symbol: 'BTCUSDT',
        lastPrice: '90234.12',
        volume24h: '15.0',
        turnover24h: '1353511.8',
        fundingRate: '-0.0001',
      },
    ],
  })
  assert.equal((await call('get_market_data', { kind: 'ticker' })).ok, true)
  respond = () => ({ s: 'BTCUSDT', ts: now, b: [['90000', '1.00']], a: [['91000', '0.001']] })
  assert.equal((await call('get_market_data', { kind: 'orderbook' })).ok, true)
  respond = () => ({
    category: 'linear',
    list: [{ symbol: 'BTCUSDT', fundingRateTimestamp: String(now), fundingRate: '-0.0001' }],
  })
  assert.deepEqual((await call('get_market_data', { kind: 'funding' })).data, {
    history: [{ timeMs: now, rate: '-0.0001' }],
  })
  respond = () => ({ category: 'linear', list: [instrument] })
  assert.equal((await call('get_market_data', { kind: 'instrument' })).ok, true)

  await verifyMarketAnalysis({
    now,
    invalid,
    call,
    exchange: {
      set respond(value: typeof respond) {
        respond = value
      },
    },
  })

  await setup('demo')
  respond = () => ({ timeSecond: String(now / 1000), timeNano: String(BigInt(now) * 1_000_000n) })
  assert.equal((await call('test_connection')).dataEnvironment, 'live')
  respond = () => ({ marginMode: 'REGULAR_MARGIN', unifiedMarginStatus: 5 })
  assert.equal((await call('test_connection', { scope: 'signed' })).environment, 'demo')
  const demoSettings = routes.get('/api/bybit-quant/settings')
  assert.ok(demoSettings)
  respond = (url, signed) => {
    assert.equal(signed, true)
    assert.equal(url.pathname, '/v5/user/query-api')
    return { readOnly: 0, permissions: { Derivatives: ['DerivativesTrade'], Wallet: ['AccountTransfer', 'Withdraw'] } }
  }
  assert.deepEqual(await (await demoSettings(new Request(permissionsUrl))).json(), {
    environment: 'demo',
    status: 'verified',
    access: 'read_write',
    permissions: ['DerivativesTrade', 'AccountTransfer', 'Withdraw'],
  })
  assert.equal(mockAssertion, undefined)
  console.log('Bybit reads and market analysis tools passed mocked routing, schema and data quality checks')
} finally {
  for (const dispose of disposers) await dispose()
  globalThis.fetch = originalFetch
  if (priorHome === undefined) delete process.env.DSH_HOME
  else process.env.DSH_HOME = priorHome
  rmSync(temporaryHome, { recursive: true, force: true })
}
