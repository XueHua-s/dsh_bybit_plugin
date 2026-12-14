import assert from 'node:assert/strict'
import { createServer } from 'node:http'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { apply } from '../dist/index.js'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.ts'
import type { HealthResponse, MarketResponse, RecentTradesResponse } from '@bybit-quant/quant-api-client'
import { marketBroker } from './market-broker-fixture.ts'
import { assertNativeOutput } from './native-tool-contract-check.ts'
import { checkNativeToolContracts } from './native-tool-contracts.ts'

const directory = mkdtempSync(join(tmpdir(), 'bybit-engine-host-'))
const health: HealthResponse = {
  status: 'ready',
  ready: true,
  environment: 'testnet',
  supervisor_state: 'running',
  restart_count: 0,
  max_restarts: 3,
  last_error: null,
  process: { rss_bytes: 100, cpu_user_seconds: 0, cpu_system_seconds: 0 },
  market: {
    state: 'connected',
    queue_depth: 0,
    received: 1,
    parsed: 1,
    discarded: 0,
    reconnects: 0,
    last_event_at: null,
    freshness_seconds: { BTCUSDT: 0 },
    exchange_lag_seconds: { BTCUSDT: 0 },
  },
  execution: { status: 'unknown', order_latency_ms: null, order_rejection_rate: null, reconciliation: 'unknown' },
}
const market: MarketResponse = {
  environment: 'testnet',
  symbol: 'BTCUSDT',
  last_price: 100,
  bid_price: null,
  ask_price: null,
  event_time_ms: Date.now(),
  received_at: new Date().toISOString(),
  partial: true,
  exchange_lag_seconds: 0,
  age_seconds: 0,
}
const depth = {
  environment: 'testnet',
  symbol: 'BTCUSDT',
  bids: [{ price: '99.00000000000001', size: '0.001' }],
  asks: [{ price: '100', size: '0.01' }],
  update_id: 10,
  sequence: 100,
  event_time_ms: Date.now(),
  received_at: new Date().toISOString(),
  exchange_lag_seconds: 0,
  age_seconds: 0,
}
const observedAt = Date.now()
const instrumentMetadata = {
  environment: 'testnet',
  source: 'bybit_v5_public_instruments',
  execution_ready: false,
  freshness: 'stale',
  first_observed_ms: observedAt - 600_000,
  observed_at_ms: observedAt - 500_000,
  metadata_sha256: 'c'.repeat(64),
  instrument: {
    category: 'spot',
    symbol: 'BTCUSDT',
    status: 'Trading',
    base_asset: 'BTC',
    quote_asset: 'USDT',
    tick_size: '0.1',
    quantity_step: '0.000001',
    quote_step: '0.0000001',
    minimum_quantity: null,
    minimum_notional: '5',
    maximum_limit_quantity: '83',
    maximum_market_quantity: '41.5',
    funding_interval_minutes: null,
  },
}
const liquidations = {
  environment: 'testnet',
  symbol: 'BTCUSDT',
  observing_since_ms: observedAt - 1000,
  truncated: false,
  events: [
    {
      event_time_ms: observedAt - 10,
      received_at_ms: observedAt,
      position_side: 'Sell',
      bankruptcy_price: '99.00000000000001',
      executed_size: '0.00100',
    },
  ],
}
const trade = {
  trade_id: 'fixture-public-trade',
  event_time_ms: observedAt - 4,
  received_at_ms: observedAt,
  sequence: 100,
  taker_side: 'Sell',
  price: '99.00000000000001',
  size: '0.00100',
  block_trade: false,
  rpi_trade: null,
} as const
const trades: RecentTradesResponse = {
  environment: 'testnet',
  symbol: 'BTCUSDT',
  observing_since_ms: observedAt - 1000,
  window_seconds: 60,
  truncated: false,
  trades: [trade],
}
const venueEvidence = {
  environment: 'testnet',
  symbol: 'BTCUSDT',
  category: 'linear',
  window_seconds: 60,
  observation_started_ms: observedAt - 1000,
  research_only: true,
  deployment_eligible: false,
  implementation_sha256: 'a'.repeat(64),
  inputs_sha256: 'b'.repeat(64),
  coverage: {
    ticker: 'ready',
    open_interest: 'warming_up',
    order_book: 'unavailable',
    liquidations: 'warming_up',
    trades: 'warming_up',
  },
  inputs: {
    captured_at_ms: observedAt,
    ticker: {
      event_time_ms: observedAt,
      mark_price: '100.003',
      index_price: '100',
      funding_rate: '0.0002',
      open_interest: '11.01',
    },
    interest_reference: null,
    book: null,
    liquidations: null,
    trades: null,
  },
  strategies: [
    'funding_basis',
    'open_interest_momentum',
    'liquidation_imbalance',
    'order_book_imbalance',
    'volume_profile',
  ].map((strategy_id, index) => ({
    strategy_id,
    version: '0.1.0',
    ready: index === 0,
    research_target_exposure: index === 0 ? 0 : null,
    reason: index === 0 ? 'funding_basis' : 'venue_input_unavailable',
    features: index === 0 ? [{ name: 'basis_bps', value: 0.3 }] : [],
    research_only: true,
    deployment_eligible: false,
  })),
}
let mode = 'ready'
let requests = 0
let arrived: (() => void) | undefined
const server = createServer((request, response) => {
  requests++
  assert.ok(request.headers.authorization === authorization, 'market capability rejected')
  assert.equal(request.headers['x-bapi-api-key'], undefined)
  if (mode === 'offline') {
    request.socket.destroy()
    return
  }
  if (mode === 'hold') {
    arrived?.()
    return
  }
  response.setHeader('content-type', 'application/json')
  if (request.url === '/api/v1/market/BTCUSDT/orderbook') {
    response.statusCode = mode === 'stale_depth' ? 503 : 200
    response.end(
      JSON.stringify(
        mode === 'stale_depth'
          ? { detail: 'unavailable' }
          : mode === 'invalid_depth'
            ? { ...depth, bids: [{ price: '99', size: '0.000' }] }
            : depth,
      ),
    )
  } else if (request.url === '/api/v1/market/BTCUSDT/liquidations') {
    response.statusCode = mode === 'no_liquidation_subscription' ? 503 : 200
    response.end(
      JSON.stringify(
        mode === 'no_liquidation_subscription'
          ? { detail: 'unavailable' }
          : mode === 'invalid_liquidations'
            ? { ...liquidations, events: [{ ...liquidations.events[0], position_side: 'unknown' }] }
            : mode === 'quiet_liquidations'
              ? { ...liquidations, events: [] }
              : liquidations,
      ),
    )
  } else if (request.url === '/api/v1/market/BTCUSDT/trades') {
    response.statusCode = mode === 'no_trade_subscription' ? 503 : 200
    const result =
      mode === 'no_trade_subscription'
        ? { detail: 'unavailable' }
        : mode === 'invalid_trades'
          ? { ...trades, trades: [{ ...trade, size: '0.000' }] }
          : mode === 'duplicate_trades'
            ? { ...trades, trades: [trade, trade] }
            : mode === 'quiet_trades'
              ? { ...trades, trades: [] }
              : trades
    response.end(JSON.stringify(result))
  } else if (request.url === '/api/v1/market/BTCUSDT/venue-evidence') {
    const result =
      mode === 'invalid_venue'
        ? { ...venueEvidence, deployment_eligible: true }
        : mode === 'duplicate_venue'
          ? { ...venueEvidence, strategies: [...venueEvidence.strategies.slice(0, 4), venueEvidence.strategies[0]] }
          : venueEvidence
    response.end(JSON.stringify(result))
  } else if (request.url === '/api/v1/market/BTCUSDT/instrument?category=spot') {
    const result =
      mode === 'wrong_instrument_category'
        ? { ...instrumentMetadata, instrument: { ...instrumentMetadata.instrument, category: 'linear' } }
        : mode === 'unsafe_instrument'
          ? { ...instrumentMetadata, execution_ready: true }
          : instrumentMetadata
    response.end(JSON.stringify(result))
  } else if (request.url?.includes('/market/')) {
    response.statusCode = mode === 'missing' ? 404 : 200
    response.end(
      JSON.stringify(
        mode === 'missing'
          ? { detail: 'not configured' }
          : mode === 'invalid'
            ? { ...market, environment: 'live' }
            : market,
      ),
    )
  } else {
    response.statusCode = mode === 'degraded' ? 503 : 200
    const healthData =
      mode === 'health_symbol_map'
        ? {
            ...health,
            market: { ...health.market, freshness_seconds: { SOLUSDT: 0.25 }, exchange_lag_seconds: { SOLUSDT: null } },
          }
        : mode === 'health_bad_freshness'
          ? { ...health, market: { ...health.market, freshness_seconds: { SOLUSDT: '0.25' } } }
          : mode === 'health_bad_lag'
            ? { ...health, market: { ...health.market, exchange_lag_seconds: { SOLUSDT: { forged: true } } } }
            : mode === 'degraded'
              ? { ...health, ready: false, status: 'degraded' }
              : health
    response.end(JSON.stringify(healthData))
  }
})
await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve))
const address = server.address()
assert.ok(address && typeof address !== 'string')
const engineBaseUrl = `http://127.0.0.1:${address.port}`
const broker = await marketBroker(engineBaseUrl)
const { path: engineCapabilitySocket, authorization } = broker
type Route = Parameters<Parameters<PluginContext['inject']>[1]>[0]['connection']['fetch'] extends {
  register(route: infer R): unknown
}
  ? R
  : never
function harness(env = 'testnet', extra: Record<string, unknown> = {}) {
  const tools = new Map<string, ToolDefinition>()
  const disposers: Array<() => void> = []
  let route: Route | undefined
  const effect: PluginContext['effect'] = (factory) => {
    const dispose = factory()
    if (dispose) disposers.push(dispose)
  }
  const ctx: PluginContext = {
    tools: {
      register: (definition) => {
        tools.set(definition.name, definition)
      },
    },
    systemPrompt: { section: () => {} },
    effect,
    credentials: {
      resolve: async () => {
        throw new Error('engine must not resolve credentials')
      },
    },
    inject: (_deps, callback) =>
      callback({
        effect,
        connection: {
          fetch: {
            register: (value) => {
              if (value.path === '/api/bybit-quant') route = value
            },
          },
        },
      }),
  }
  apply(ctx, {
    env,
    engineBaseUrl,
    engineCapabilitySocket,
    credentialsFile: join(directory, 'missing-credentials.json'),
    stateFile: join(directory, `${env}.json`),
    ...extra,
  })
  return {
    tools,
    route,
    close: () => {
      for (const dispose of disposers.toReversed()) dispose()
    },
  }
}
async function call(
  host: ReturnType<typeof harness>,
  name: string,
  args: Record<string, unknown> = {},
  signal?: AbortSignal,
) {
  const tool = host.tools.get(name)
  assert.ok(tool)
  const result = (await tool.execute(args, signal ? { signal } : {})) as Record<string, unknown>
  assertNativeOutput(tool, result)
  return result
}
try {
  await checkNativeToolContracts()
  const unconfigured = harness('testnet', { engineCapabilitySocket: undefined })
  assert.equal((await call(unconfigured, 'quant_get_engine_status')).code, 'capability_unavailable')
  unconfigured.close()
  const host = harness()
  assert.equal(requests, 0, 'no background service requests')
  assert.equal(host.tools.get('quant_get_market_snapshot')?.parameters.additionalProperties, false)
  let result = await call(host, 'quant_get_engine_status')
  assert.equal(result.ok, true)
  assert.equal(result.executionReady, false)
  assert.equal((result.data as HealthResponse).execution.status, 'unknown')
  mode = 'health_symbol_map'
  result = await call(host, 'quant_get_engine_status')
  assert.deepEqual((result.data as HealthResponse).market?.freshness_seconds, { SOLUSDT: 0.25 })
  assert.deepEqual((result.data as HealthResponse).market?.exchange_lag_seconds, { SOLUSDT: null })
  for (const invalid of ['health_bad_freshness', 'health_bad_lag']) {
    mode = invalid
    assert.equal((await call(host, 'quant_get_engine_status')).code, 'invalid_response')
  }
  mode = 'degraded'
  result = await call(host, 'quant_get_engine_status')
  assert.equal(result.ok, true)
  assert.equal(result.status, 503)
  assert.equal((result.data as HealthResponse).ready, false)
  mode = 'ready'
  result = await call(host, 'quant_get_market_snapshot', { symbol: 'BTCUSDT' })
  assert.equal((result.data as MarketResponse).partial, true)
  assert.equal((result.data as MarketResponse).bid_price, null)
  assert.equal(result.category, 'linear')
  result = await call(host, 'quant_get_market_orderbook', { symbol: 'BTCUSDT' })
  assert.deepEqual(result.data, depth)
  assert.equal(result.executionReady, false)
  mode = 'stale_depth'
  assert.equal((await call(host, 'quant_get_market_orderbook', { symbol: 'BTCUSDT' })).code, 'unavailable')
  mode = 'invalid_depth'
  assert.equal((await call(host, 'quant_get_market_orderbook', { symbol: 'BTCUSDT' })).code, 'invalid_response')
  mode = 'ready'
  result = await call(host, 'quant_get_market_liquidations', { symbol: 'BTCUSDT' })
  assert.deepEqual(result.data, liquidations)
  assert.equal(result.executionReady, false)
  mode = 'quiet_liquidations'
  result = await call(host, 'quant_get_market_liquidations', { symbol: 'BTCUSDT' })
  assert.deepEqual(result.data, { ...liquidations, events: [] })
  mode = 'no_liquidation_subscription'
  assert.equal((await call(host, 'quant_get_market_liquidations', { symbol: 'BTCUSDT' })).code, 'unavailable')
  mode = 'invalid_liquidations'
  assert.equal((await call(host, 'quant_get_market_liquidations', { symbol: 'BTCUSDT' })).code, 'invalid_response')
  mode = 'ready'
  assert.ok(Array.isArray(host.tools.get('quant_get_market_trades')?.output.schema.oneOf))
  result = await call(host, 'quant_get_market_trades', { symbol: 'BTCUSDT' })
  assert.deepEqual(result.data, trades)
  assert.equal(result.executionReady, false)
  mode = 'quiet_trades'
  assert.deepEqual((await call(host, 'quant_get_market_trades', { symbol: 'BTCUSDT' })).data, { ...trades, trades: [] })
  for (const [failure, code] of [
    ['invalid_trades', 'invalid_response'],
    ['duplicate_trades', 'invalid_response'],
    ['no_trade_subscription', 'unavailable'],
  ] as const) {
    mode = failure
    assert.equal((await call(host, 'quant_get_market_trades', { symbol: 'BTCUSDT' })).code, code)
  }
  mode = 'ready'
  const venueTool = 'quant_get_venue_strategy_evidence'
  assert.ok(Array.isArray(host.tools.get(venueTool)?.output.schema.oneOf))
  result = await call(host, venueTool, { symbol: 'BTCUSDT' })
  assert.deepEqual(result.data, venueEvidence)
  assert.equal(result.executionReady, false)
  for (const failure of ['invalid_venue', 'duplicate_venue']) {
    mode = failure
    assert.equal((await call(host, venueTool, { symbol: 'BTCUSDT' })).code, 'invalid_response')
  }
  mode = 'ready'
  const instrumentTool = 'quant_get_instrument_metadata'
  const scope = { symbol: 'BTCUSDT', category: 'spot' }
  assert.ok(Array.isArray(host.tools.get(instrumentTool)?.output.schema.oneOf))
  result = await call(host, instrumentTool, scope)
  assert.equal(result.category, 'spot')
  assert.equal(result.executionReady, false)
  assert.deepEqual(result.data, instrumentMetadata)
  for (const failure of ['wrong_instrument_category', 'unsafe_instrument']) {
    mode = failure
    assert.equal((await call(host, instrumentTool, scope)).code, 'invalid_response')
  }
  const beforeInvalid = requests
  assert.equal((await call(host, instrumentTool, { ...scope, category: 'inverse' })).code, 'invalid_arguments')
  assert.equal((await call(host, instrumentTool, { ...scope, path: '/tmp/fixture' })).code, 'invalid_arguments')
  assert.equal(requests, beforeInvalid)
  mode = 'ready'
  const count = requests
  for (const args of [{ symbol: '../bad' }, { symbol: 'BTCUSDT', category: 'spot' }, { symbol: 'btc' }]) {
    assert.equal((await call(host, 'quant_get_market_snapshot', args)).code, 'invalid_arguments')
    assert.equal((await call(host, 'quant_get_market_orderbook', args)).code, 'invalid_arguments')
    assert.equal((await call(host, 'quant_get_market_liquidations', args)).code, 'invalid_arguments')
    assert.equal((await call(host, 'quant_get_market_trades', args)).code, 'invalid_arguments')
    assert.equal((await call(host, venueTool, args)).code, 'invalid_arguments')
  }
  assert.equal((await call(host, 'quant_get_engine_status', { apiKey: 'not-a-real-key' })).code, 'invalid_arguments')
  assert.equal(requests, count)
  mode = 'missing'
  assert.equal((await call(host, 'quant_get_market_snapshot', { symbol: 'BTCUSDT' })).code, 'not_found')
  mode = 'invalid'
  assert.equal((await call(host, 'quant_get_market_snapshot', { symbol: 'BTCUSDT' })).code, 'invalid_response')
  mode = 'offline'
  assert.equal((await call(host, 'quant_get_engine_status')).code, 'network_error')
  mode = 'hold'
  assert.equal((await call(host, 'quant_get_engine_status')).code, 'timeout')
  mode = 'ready'
  assert.ok(host.route)
  const view = (await (await host.route.fetch(new Request('http://localhost/api/bybit-quant?view=engine'))).json()) as {
    ok: boolean
  }
  assert.equal(view.ok, true)
  const facts = (await (
    await host.route.fetch(new Request('http://localhost/api/bybit-quant?view=health'))
  ).json()) as { engine: { ok: boolean } }
  assert.equal(facts.engine.ok, true)
  const mismatch = harness('demo')
  const before = requests
  assert.equal((await call(mismatch, 'quant_get_engine_status')).code, 'environment_mismatch')
  assert.equal((await call(mismatch, 'quant_get_market_snapshot', { symbol: 'BTCUSDT' })).code, 'environment_mismatch')
  assert.equal((await call(mismatch, 'quant_get_market_trades', { symbol: 'BTCUSDT' })).code, 'environment_mismatch')
  assert.equal((await call(mismatch, venueTool, { symbol: 'BTCUSDT' })).code, 'environment_mismatch')
  assert.equal(requests, before)
  mismatch.close()
  assert.throws(() => harness('testnet', { engineBaseUrl: 'https://example.com' }), /invalid_config/)
  mode = 'hold'
  const controller = new AbortController()
  let start = new Promise<void>((resolve) => {
    arrived = resolve
  })
  const pending = call(host, 'quant_get_engine_status', {}, controller.signal)
  await start
  controller.abort()
  assert.equal((await pending).code, 'cancelled')
  start = new Promise<void>((resolve) => {
    arrived = resolve
  })
  const closing = call(host, 'quant_get_engine_status')
  await start
  host.close()
  assert.equal((await closing).code, 'closed')
  assert.equal((await call(host, 'quant_get_engine_status')).code, 'closed')
  mode = 'ready'
  const independent = await fetch(`${engineBaseUrl}/api/v1/health`, { headers: { authorization } })
  assert.equal(independent.status, 200, 'Host unload must not kill service')
  console.log(
    'ok engine Host: strict tools, authenticated route, partial/degraded data, env fence, abort/unload, independent service',
  )
} finally {
  await broker.close()
  server.closeAllConnections()
  await new Promise<void>((resolve) => server.close(() => resolve()))
  rmSync(directory, { recursive: true, force: true })
}
