import assert from 'node:assert/strict'
import { test } from 'vitest'
import { createQuantApiClient } from '../dist/index.js'
import type { HealthResponse, MarketResponse, StrategyEvidenceRequest, StrategyEvidenceResponse } from '../src/index.ts'
import type { StrategyStudy } from '../src/strategy.ts'

const health: HealthResponse = {
  environment: 'testnet',
  status: 'ready',
  ready: true,
  supervisor_state: 'running',
  restart_count: 0,
  max_restarts: 2,
  last_error: null,
  process: { rss_bytes: 1024, cpu_user_seconds: 0, cpu_system_seconds: 0 },
  market: null,
  execution: { status: 'unknown', reconciliation: 'unknown' },
}
const market: MarketResponse = {
  environment: 'testnet',
  symbol: 'BTCUSDT',
  last_price: 100,
  ask_price: null,
  bid_price: null,
  event_time_ms: 123,
  received_at: '2026-11-17T00:00:00Z',
  partial: true,
  exchange_lag_seconds: 0,
  age_seconds: 0,
}

test('reads the authenticated market catalog and binds paging to the requested scope', async () => {
  const cursor = 'a'.repeat(64) + '.ETHUSDT'
  const capability = 'synthetic-market-catalog-observer-token'
  let next: string | null = cursor
  const client = createQuantApiClient({
    engineCapability: () => capability,
    fetch: async (request) => {
      assert.ok(request instanceof Request)
      const url = new URL(request.url)
      assert.equal(url.pathname, '/api/v1/instruments')
      assert.equal(url.searchParams.get('category'), 'linear')
      assert.equal(request.headers.get('authorization'), 'Bearer ' + capability)
      return Response.json({
        environment: 'testnet',
        source: 'bybit_v5_public_instruments',
        execution_ready: false,
        category: 'linear',
        observed_at_ms: 125,
        instruments: [{ symbol: 'ETHUSDT', base_asset: 'ETH', quote_asset: 'USDT', status: 'Trading' }],
        next_cursor: next,
      })
    },
  })
  const first = await client.instruments({ category: 'linear', limit: 1 })
  assert.ok(first.ok && first.data.next_cursor === cursor)
  next = 'a'.repeat(64) + '.SOLUSDT'
  assert.deepEqual(await client.instruments({ category: 'linear', limit: 1 }), {
    ok: false,
    code: 'invalid_response',
    status: 200,
  })
  next = null
  assert.equal((await client.instruments({ category: 'linear', cursor })).ok, false)
  assert.deepEqual(await client.instruments({ category: 'linear', limit: 101 }), { ok: false, code: 'invalid_request' })
  client.close()
})

const evidenceRequest: StrategyEvidenceRequest = {
  symbol: 'BTCUSDT',
  market: 'linear',
  interval: '60',
  bars: [{ timestamp_ms: 123, open: 100, high: 101, low: 99, close: 100, volume: 10 }],
  funding_rate: null,
}
const evidence: StrategyEvidenceResponse = {
  symbol: 'BTCUSDT',
  market: 'linear',
  interval: '60',
  snapshot_status: 'fresh',
  snapshot_age_ms: 1,
  newest_timestamp_ms: 123,
  strategy_count: 1,
  research_only: true,
  deployment_eligible: false,
  strategies: [
    {
      strategy_id: 'sma_cross',
      name: 'SMA Cross',
      version: '1',
      source_repository: 'https://github.com/example/research',
      source_commit: null,
      license: 'MIT',
      lifecycle_status: 'research',
      validation_status: 'not_started',
      supported_markets: ['linear'],
      ready: false,
      research_target_exposure: null,
      reason: 'not_ready',
      features: [],
      research_only: true,
      deployment_eligible: false,
    },
  ],
}
const json = (value: unknown, status = 200) =>
  new Response(JSON.stringify(value), { status, headers: { 'content-type': 'application/json' } })
const withResponse = (response: () => Response) => createQuantApiClient({ fetch: async () => response() })

test('generated health DTOs validate 200 and 503 without exposing diagnostic text', async () => {
  assert.deepEqual(await withResponse(() => json(health)).health(), { ok: true, status: 200, data: health })
  const unavailable = { ...health, status: 'unavailable', ready: false, last_error: 'private upstream detail' }
  const result = await withResponse(() => json(unavailable, 503)).health()
  assert.equal(result.ok, true)
  if (result.ok) assert.equal(result.data.last_error, 'engine_error')
  for (const [body, status] of [
    [health, 503],
    [unavailable, 200],
  ] as const)
    assert.equal((await withResponse(() => json(body, status)).health()).ok, false)
})

test('wire validation rejects malformed, extra, huge, nonfinite and mismatched DTOs', async () => {
  for (const value of [
    { ...market, last_price: '100' },
    { ...market, extra: true },
    { ...market, event_time_ms: 1e100 },
    { ...market, symbol: 'ETHUSDT' },
    { ...market, age_seconds: -1 },
    { ...market, last_price: 0 },
  ]) {
    assert.deepEqual(await withResponse(() => json(value)).market('BTCUSDT'), {
      ok: false,
      code: 'invalid_response',
      status: 200,
    })
  }
  assert.deepEqual(
    await withResponse(
      () => new Response('{"last_price":1e999}', { headers: { 'content-type': 'application/json' } }),
    ).market('BTCUSDT'),
    { ok: false, code: 'invalid_response', status: 200 },
  )
  assert.deepEqual(await withResponse(() => json(market)).market('BTCUSDT'), { ok: true, status: 200, data: market })
  assert.deepEqual(
    await withResponse(() => json({ ...health, process: { ...health.process, cpu_user_seconds: -1e100 } })).health(),
    { ok: false, code: 'invalid_response', status: 200 },
  )
})

test('only literal numeric loopback HTTP origins and bounded config accepted', () => {
  for (const baseUrl of [
    'https://127.0.0.1',
    'http://localhost',
    'http://example.com',
    'http://127.0.0.1/?x=1',
    'http://user:pass@127.0.0.1',
    'http://127.0.0.1/#x',
    'http://127.0.0.1/api',
    'http://2130706433',
    'http://0177.0.0.1',
  ])
    assert.throws(() => createQuantApiClient({ baseUrl }), /invalid_config/u)
  createQuantApiClient({ baseUrl: 'http://[::1]:8765' }).close()
  assert.throws(() => createQuantApiClient({ timeoutMs: 0 }), /invalid_config/u)
  assert.throws(() => createQuantApiClient({ maxResponseBytes: Infinity }), /invalid_config/u)
})

test('symbol errors and provider failures are safe result codes', async () => {
  const client = withResponse(() => json({ detail: 'sensitive provider text' }, 503))
  assert.deepEqual(await client.market('../private'), { ok: false, code: 'invalid_symbol' })
  assert.deepEqual(await client.market('BTCUSDT'), { ok: false, code: 'unavailable', status: 503 })
  assert.deepEqual(await withResponse(() => json({}, 404)).market('BTCUSDT'), {
    ok: false,
    code: 'not_found',
    status: 404,
  })
  assert.deepEqual(
    await createQuantApiClient({
      fetch: async () => {
        throw new Error('secret text')
      },
    }).health(),
    { ok: false, code: 'network_error' },
  )
})

test('redirect, oversized and malformed body blocked', async () => {
  assert.deepEqual(
    await withResponse(() => new Response(null, { status: 302, headers: { location: 'http://example.com' } })).health(),
    { ok: false, code: 'redirect_rejected' },
  )
  assert.deepEqual(
    await createQuantApiClient({ maxResponseBytes: 256, fetch: async () => json('x'.repeat(300)) }).health(),
    { ok: false, code: 'response_too_large' },
  )
  assert.deepEqual(
    await withResponse(() => new Response('invalid', { headers: { 'content-type': 'application/json' } })).health(),
    { ok: false, code: 'invalid_response' },
  )
  assert.deepEqual(await withResponse(() => new Response('{}')).health(), { ok: false, code: 'invalid_response' })
})

test('deadline resolves even when injected fetch ignores abort', async () => {
  const client = createQuantApiClient({ timeoutMs: 15, fetch: async () => new Promise<Response>(() => {}) })
  assert.deepEqual(await client.health(), { ok: false, code: 'timeout' })
})

test('caller cancellation and close cancel in-flight and reject future work', async () => {
  const client = createQuantApiClient({ fetch: async () => new Promise<Response>(() => {}) })
  const controller = new AbortController()
  const pending = client.health({ signal: controller.signal })
  controller.abort('arbitrary private reason')
  assert.deepEqual(await pending, { ok: false, code: 'cancelled' })
  const second = client.health()
  client.close()
  assert.deepEqual(await second, { ok: false, code: 'closed' })
  assert.deepEqual(await client.health(), { ok: false, code: 'closed' })
})

test('deadline includes stalled streaming body and releases reader', async () => {
  let cancelled = false
  const client = createQuantApiClient({
    timeoutMs: 15,
    fetch: async (request) => {
      assert.equal((request as Request).redirect, 'manual')
      return new Response(
        new ReadableStream<Uint8Array>({
          start(controller) {
            controller.enqueue(new TextEncoder().encode('{'))
          },
          cancel() {
            cancelled = true
          },
        }),
        { headers: { 'content-type': 'application/json' } },
      )
    },
  })
  assert.deepEqual(await client.health(), { ok: false, code: 'timeout' })
  assert.equal(cancelled, true)
})

test('engine-accepted future event lag is preserved', async () => {
  const data = { ...market, exchange_lag_seconds: -4.5 }
  assert.deepEqual(await withResponse(() => json(data)).market('BTCUSDT'), { ok: true, status: 200, data })
})

test('passive tape studies require exact irregular windows and depth coverage', async () => {
  const start = 1_700_000_000_000
  const digest = 'a'.repeat(64)
  const refs = [
    { strategy_id: 'grid', version: '0.1.0' },
    { strategy_id: 'market_making', version: '0.1.0' },
  ]
  const scopes = [
    [0, 25],
    [25, 500],
    [500, 1400],
    [1400, 1800],
    [0, 1800],
  ] as const
  const phases = ['backtest', 'out_of_sample', 'walk_forward', 'walk_forward', 'native'] as const
  const windows = scopes.map(([left, right], index) => ({
    phase: phases[index]!,
    start_ms: start + left,
    end_ms: start + right,
    samples: index === 4 ? 8 : 2,
    signal_ready_samples: index === 4 ? 8 : 2,
    train_start_ms: null,
    train_end_ms: null,
    trace_sha256: digest,
    artifact_sha256: digest,
    metrics: [{ name: 'filled_orders', value: 0 }],
  }))
  const study: StrategyStudy = {
    dataset: {
      kind: 'passive_tape',
      dataset_version: 'tape-v1',
      symbol: 'BTCUSDT',
      source: 'offline_fixture',
      depth_records: 8,
      trades: 0,
      first_capture_ms: start,
      last_capture_ms: start + 1800,
      archive_bytes_sha256: digest,
      assumptions_sha256: digest,
      capture_implementation_sha256: digest,
      strategy_ids: ['grid', 'market_making'],
    },
    research_only: true,
    deployment_eligible: false,
    replays: refs.map((ref) => ({
      ...ref,
      engine: 'nautilus_trader',
      engine_version: '1.231.0',
      implementation_sha256: digest,
      defaults_sha256: digest,
      metrics_code_sha256: digest,
      windows,
    })),
  }
  const compare = (value: unknown) =>
    withResponse(() => json(value)).strategies.run({ dataset_version: 'tape-v1', strategies: refs })
  assert.deepEqual(await compare(study), { ok: true, status: 200, data: study })
  const receipt = { id: digest, study }
  const recorded = createQuantApiClient({
    fetch: async (request) => {
      assert.ok(request instanceof Request)
      assert.equal(
        new URL(request.url).pathname,
        request.method === 'POST' ? '/api/v1/backtests' : '/api/v1/backtests/' + digest,
      )
      return json(receipt)
    },
  })
  assert.deepEqual(await recorded.strategies.recordBacktest({ dataset_version: 'tape-v1', strategies: refs }), {
    ok: true,
    status: 200,
    data: receipt,
  })
  assert.deepEqual(await recorded.strategies.backtest(digest), { ok: true, status: 200, data: receipt })
  assert.deepEqual(await withResponse(() => json({ ...receipt, id: 'b'.repeat(64) })).strategies.backtest(digest), {
    ok: false,
    status: 200,
    code: 'invalid_response',
  })
  recorded.close()
  for (const value of [
    { ...study, dataset: { ...study.dataset, depth_records: 9 } },
    { ...study, dataset: { ...study.dataset, strategy_ids: ['grid', 'grid'] } },
    {
      ...study,
      replays: study.replays.map((row) => ({
        ...row,
        windows: row.windows.map((window, index) =>
          index === 1 ? { ...window, start_ms: window.start_ms + 1 } : window,
        ),
      })),
    },
  ]) {
    assert.deepEqual(await compare(value), { ok: false, status: 200, code: 'invalid_response' })
  }
})

test('pair studies require two distinct legs and causally fitted windows', async () => {
  const hour = 3_600_000
  const first = 470_000 * hour
  const initial = first + 129 * hour
  const digest = 'a'.repeat(64)
  const ref = { strategy_id: 'statistical_arbitrage', version: '0.1.0' }
  const scopes = [
    ['backtest', 0, 30],
    ['out_of_sample', 30, 60],
    ['walk_forward', 60, 90],
    ['walk_forward', 90, 120],
    ['native', 0, 120],
  ] as const
  const windows = scopes.map(([phase, start, end]) => {
    const cutoff = initial + ((phase === 'walk_forward' ? start : 0) - 1) * hour
    const qualified = start !== 60
    return {
      phase,
      start_ms: initial + start * hour,
      end_ms: initial + end * hour,
      samples: end - start,
      signal_ready_samples: qualified ? end - start : 0,
      train_start_ms: cutoff - 128 * hour,
      train_end_ms: cutoff,
      trace_sha256: digest,
      artifact_sha256: digest,
      metrics: [
        { name: 'pair_qualified', value: qualified },
        { name: 'peak_hedge_residual_usdt', value: 3.2 },
        { name: 'cointegration_p_value', value: qualified ? 0.018 : null },
        { name: 'terminal_imbalance', value: false },
      ],
    }
  })
  const study: StrategyStudy = {
    dataset: {
      kind: 'paired_candles',
      dataset_version: 'pair-v1',
      symbol: 'BTCUSDT',
      hedge_symbol: 'ETHUSDT',
      source: 'offline_fixture',
      candles: 250,
      first_bar_ms: first,
      last_close_ms: first + 250 * hour,
      replay_start_ms: initial,
      delay_hours: 1,
      calibration_bars: 128,
      archive_bytes_sha256: digest,
      dependent_data_sha256: 'b'.repeat(64),
      hedge_data_sha256: 'c'.repeat(64),
      assumptions_sha256: digest,
      statsmodels_version: '0.15.0',
      strategy_ids: ['statistical_arbitrage'],
    },
    research_only: true,
    deployment_eligible: false,
    replays: [
      {
        ...ref,
        engine: 'nautilus_trader',
        engine_version: '1.231.0',
        implementation_sha256: digest,
        defaults_sha256: digest,
        metrics_code_sha256: digest,
        windows,
      },
    ],
  }
  const run = (value: unknown) =>
    withResponse(() => json(value)).strategies.run({ dataset_version: 'pair-v1', strategies: [ref] })
  assert.deepEqual(await run(study), { ok: true, status: 200, data: study })
  const changedWindow = (index: number, patch: Partial<(typeof windows)[number]>) => ({
    ...study,
    replays: [
      {
        ...study.replays[0],
        windows: windows.map((window, row) => (row === index ? { ...window, ...patch } : window)),
      },
    ],
  })
  for (const value of [
    { ...study, dataset: { ...study.dataset, hedge_symbol: 'BTCUSDT' } },
    changedWindow(1, { train_end_ms: windows[1]!.start_ms }),
    changedWindow(2, { signal_ready_samples: windows[2]!.samples }),
    changedWindow(4, { end_ms: windows[4]!.end_ms - hour }),
  ]) {
    assert.deepEqual(await run(value), { ok: false, status: 200, code: 'invalid_response' })
  }
})

test('strategy evidence accepts only matching, research-only responses', async () => {
  let calls = 0
  const client = createQuantApiClient({
    fetch: async (request) => {
      calls += 1
      const wireRequest = request instanceof Request ? request : new Request(request)
      assert.equal(wireRequest.method, 'POST')
      assert.equal(new URL(wireRequest.url).pathname, '/api/v1/research/strategy-evidence')
      const body = await wireRequest.json()
      assert.deepEqual(body, evidenceRequest)
      return json(evidence)
    },
  })
  assert.deepEqual(await client.strategyEvidence(evidenceRequest), { ok: true, status: 200, data: evidence })
  assert.equal(calls, 1)
})

test('strategy evidence fails closed for invalid requests, HTTP errors, and mismatched or approved responses', async () => {
  let calls = 0
  const client = createQuantApiClient({
    fetch: async () => {
      calls += 1
      return json(evidence)
    },
  })
  assert.deepEqual(
    await client.strategyEvidence({ ...evidenceRequest, bars: [{ ...evidenceRequest.bars[0]!, timestamp_ms: -1 }] }),
    { ok: false, code: 'invalid_request' },
  )
  assert.equal(calls, 0, 'invalid request must be rejected before transport')
  assert.deepEqual(
    await createQuantApiClient({ fetch: async () => json({ detail: 'private error' }, 503) }).strategyEvidence(
      evidenceRequest,
    ),
    { ok: false, code: 'unavailable', status: 503 },
  )
  for (const value of [
    { ...evidence, symbol: 'ETHUSDT' },
    { ...evidence, deployment_eligible: true },
    { ...evidence, strategies: [{ ...evidence.strategies[0], research_only: false }] },
    { ...evidence, strategies: [{ ...evidence.strategies[0], ready: true }] },
  ]) {
    assert.deepEqual(await createQuantApiClient({ fetch: async () => json(value) }).strategyEvidence(evidenceRequest), {
      ok: false,
      code: 'invalid_response',
      status: 200,
    })
  }
})
