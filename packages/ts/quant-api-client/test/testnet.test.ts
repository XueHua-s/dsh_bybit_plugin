import { expect, test } from 'vitest'
import {
  createMainnetReadClient,
  createDemoReadClient,
  createTestnetReadClient,
  type TestnetEntryReceipt,
  type TestnetStatus,
  type TestnetStrategyExecutionEvidence,
  type TestnetStrategyPlan,
  type TestnetStrategyPerformance,
  type TestnetStrategyReceipt,
  type VenueHistoryView,
} from '../src/index.js'

const status: TestnetStatus = {
  environment: 'testnet',
  session_id: 'fixture',
  generation: 1,
  reconciliation_revision: 2,
  reconciliation_fresh: true,
  private_stream_healthy: true,
  protected: true,
  entry_mode: 'open',
  entry_revision: 0,
  managed_pending: 0,
  native_state: 'connected',
  private_reconnects: 0,
  market_queue: 0,
  execution_queue: 0,
  scheduling_allowed: true,
}
const options = {
  baseUrl: 'http://127.0.0.1:8767',
  sessionId: 'fixture',
  serviceCapability: () => 'synthetic-testnet-observation-capability',
}

test('validates the signed strategy execution against the requested decision', async () => {
  const leg: TestnetStrategyExecutionEvidence['legs'][number] = {
    leg: 'initial',
    action: 'reduce',
    command_id: 'command',
    command_state: 'cancelled',
    symbol: 'BTCUSDT',
    side: 'sell',
    strategy: { strategy_id: 'sma_cross', version: '0.1.0' },
    evaluation_ref: 'sha256:' + 'a'.repeat(64),
    decision_at_ms: 1000,
    regime: 'trend_down',
    signal_funding_rate: 0.0001,
    reference_mid_usdt: '100',
    filled_quantity: '0.5',
    fill_count: 2,
    average_fill_price: '99',
    fee_usdt: null,
    slippage_bps: '100',
    reconciliation_revision: 3,
    reconciled_at_ms: 1100,
    reconciliation_sha256: 'b'.repeat(64),
  }
  const valid = {
    environment: 'testnet',
    source: 'signed_reconciliation',
    session_id: 'fixture',
    request_id: 'decision',
    legs: [leg],
  } satisfies TestnetStrategyExecutionEvidence
  let body: TestnetStrategyExecutionEvidence = valid
  const client = createTestnetReadClient({
    ...options,
    fetch: async (input) => {
      expect(new URL(new Request(input).url).searchParams.get('request_id')).toBe('decision')
      return Response.json(body)
    },
  })
  try {
    expect(await client.strategyExecution('decision')).toEqual({ ok: true, status: 200, data: valid })
    body = { ...valid, request_id: 'other' }
    expect(await client.strategyExecution('decision')).toMatchObject({ ok: false, code: 'invalid_response' })
    body = { ...valid, legs: [leg, leg] }
    expect(await client.strategyExecution('decision')).toMatchObject({ ok: false, code: 'invalid_response' })
  } finally {
    client.close()
  }
})

test('keeps the signed position report within the requested symbol, window and coverage', async () => {
  const query = { symbol: 'BTCUSDT', start_ms: 1000, end_ms: 2000 }
  const valid: TestnetStrategyPerformance = {
    ...query,
    session_id: 'fixture',
    environment: 'testnet',
    source: 'signed_position_ledger',
    covered_ms: 950,
    gap_count: 1,
    read_limit_reached: false,
    open_position_seen: false,
    unattributed_closures: 0,
    ambiguous_movements: 0,
    closed_positions_omitted: 0,
    closed_positions: [],
  }
  let body = valid
  let expectedQuery = '?symbol=BTCUSDT&start_ms=1000&end_ms=2000'
  const client = createTestnetReadClient({
    ...options,
    fetch: async (input) => {
      const req = new Request(input)
      expect(req.method).toBe('GET')
      expect(new URL(req.url).search).toBe(expectedQuery)
      expect(req.headers.get('authorization')).toBe('Bearer synthetic-testnet-observation-capability')
      return Response.json(body)
    },
  })
  try {
    expect(await client.strategyPerformance(query)).toEqual({ ok: true, status: 200, data: valid })
    body = { ...valid, symbol: 'ETHUSDT' }
    expect(await client.strategyPerformance(query)).toMatchObject({ ok: false, code: 'invalid_response' })
    body = { ...valid, covered_ms: 1001 }
    expect(await client.strategyPerformance(query)).toMatchObject({ ok: false, code: 'invalid_response' })
    expect(await client.strategyPerformance({ ...query, end_ms: 999 })).toMatchObject({
      ok: false,
      code: 'invalid_request',
    })
    const carry = { ...query, opened_since_ms: 500 }
    expectedQuery += '&opened_since_ms=500'
    const position: TestnetStrategyPerformance['closed_positions'][number] = {
      strategy: { strategy_id: 'sma_cross', version: '0.1.0' },
      evaluation_ref: 'sha256:' + 'a'.repeat(64),
      opening_request_id: 'previous-window',
      side: 'long',
      opened_at_ms: 800,
      closed_at_ms: 1600,
      first_revision: 2,
      confirmed_revision: 6,
      gross_pnl_usdt: '2',
      funding_usdt: '0.02',
      fees_usdt: '0.12',
      net_pnl_usdt: '1.9',
      sampled_drawdown_usdt: '0.3',
      mark_samples: 2,
      opening_regime: 'trend_up',
      entry_notional_usdt: '120',
      entry_slippage_bps: '0.05',
    }
    body = { ...valid, opened_since_ms: 500, closed_positions: [position] }
    expect(await client.strategyPerformance(carry)).toEqual({ ok: true, status: 200, data: body })
    body = { ...body, opened_since_ms: 501 }
    expect(await client.strategyPerformance(carry)).toMatchObject({ ok: false, code: 'invalid_response' })
    body = { ...valid, opened_since_ms: 500, closed_positions: [{ ...position, closed_at_ms: 1000 }] }
    expect(await client.strategyPerformance(carry)).toMatchObject({ ok: false, code: 'invalid_response' })
  } finally {
    client.close()
  }
})

test('fences capability to the local origin and validates the scoped status', async () => {
  const client = createTestnetReadClient({
    ...options,
    fetch: async (input) => {
      const request = new Request(input)
      expect(new URL(request.url).origin).toBe(options.baseUrl)
      expect(request.headers.get('authorization')).toBe('Bearer synthetic-testnet-observation-capability')
      return Response.json(status)
    },
  })
  try {
    expect(await client.status()).toEqual({ ok: true, status: 200, data: status })
  } finally {
    client.close()
  }
})

test.each(['testnet', 'mainnet', 'demo'] as const)(
  'binds %s history to the configured session and query window',
  async (environment) => {
    const create =
      environment === 'testnet'
        ? createTestnetReadClient
        : environment === 'demo'
          ? createDemoReadClient
          : createMainnetReadClient
    const query = { kind: 'fills', start_ms: 1000, end_ms: 2000, page: 'h'.repeat(32) } as const
    const page = {
      environment,
      session_id: options.sessionId,
      source: 'bybit_history',
      kind: 'fills',
      start_ms: 1000,
      end_ms: 2000,
      next_page: null,
      window_limit_reached: false,
      rows: [
        {
          order_id: 'order',
          trade_id: 'fill',
          symbol: 'BTCUSDT',
          side: 'Buy',
          time_ms: 1500,
          quantity: '0.001',
          price: '123.45',
          fee: '0.01',
          fee_currency: 'USDT',
        },
      ],
    } satisfies VenueHistoryView
    let value: unknown = page
    const client = create({
      ...options,
      fetch: async (input) => {
        const url = new URL(new Request(input).url)
        expect(url.origin).toBe(options.baseUrl)
        expect(url.pathname).toBe(`/api/v1/${environment}/venue-history`)
        expect(Object.fromEntries(url.searchParams)).toEqual({ ...query, start_ms: '1000', end_ms: '2000' })
        return Response.json(value)
      },
    })
    try {
      expect(await client.venueHistory(query)).toMatchObject({ ok: true, data: page })
      for (value of [
        { ...page, environment: environment === 'demo' ? 'testnet' : 'demo' },
        { ...page, session_id: 'other-session' },
        { ...page, start_ms: 900 },
        { ...page, rows: [{ ...page.rows[0], time_ms: 2200 }] },
        { ...page, cursor: 'raw-venue-cursor' },
        { ...page, next_page: query.page },
        { ...page, rows: [page.rows[0], page.rows[0]] },
      ])
        expect(await client.venueHistory(query)).toMatchObject({ ok: false, code: 'invalid_response' })
    } finally {
      client.close()
    }
  },
)

test('rejects wrongly scoped, inconsistent or credential-bearing status data', async () => {
  for (const value of [
    { ...status, session_id: 'different' },
    { ...status, entry_mode: 'freeze' },
    { ...status, capability: 'unexpected-secret-field' },
  ]) {
    const client = createTestnetReadClient({ ...options, fetch: async () => Response.json(value) })
    try {
      expect(await client.status()).toMatchObject({ ok: false, code: 'invalid_response' })
    } finally {
      client.close()
    }
  }
})

test('retains the original request identity in the query and response', async () => {
  const client = createTestnetReadClient({
    ...options,
    fetch: async (input) => {
      const url = new URL(new Request(input).url)
      expect(url.pathname).toBe('/api/v1/testnet/commands/by-request')
      expect(url.searchParams.get('request_id')).toBe('..')
      return Response.json({
        environment: 'testnet',
        session_id: 'fixture',
        request_id: 'different',
        command_id: 'ledger-id',
        client_order_id: 'native-id',
        state: 'cancelled',
        cumulative_filled: '0.00000001',
      })
    },
  })
  try {
    expect(await client.command('..')).toMatchObject({ ok: false, code: 'invalid_response' })
    expect(await client.command('unsafe/identifier')).toMatchObject({ ok: false, code: 'invalid_request' })
  } finally {
    client.close()
  }
})

test('uses only the control capability and reports uncertain entry-control outcomes without resubmitting', async () => {
  const receipt: TestnetEntryReceipt = {
    environment: 'testnet',
    session_id: 'fixture',
    request_id: 'control-1',
    action: 'stop',
    entry_mode: 'stop',
    entry_revision: 5,
    applied_revision: 5,
  }
  let reply = () => Response.json(receipt)
  let calls = 0
  const client = createTestnetReadClient({
    ...options,
    controlCapability: () => 'synthetic-testnet-control-capability',
    fetch: async (input) => {
      calls++
      const request = new Request(input)
      expect(request.method).toBe('POST')
      expect(new URL(request.url).pathname).toBe('/api/v1/testnet/entry-control')
      expect(request.headers.get('authorization')).toBe('Bearer synthetic-testnet-control-capability')
      expect(await request.json()).toEqual({
        environment: 'testnet',
        session_id: 'fixture',
        request_id: 'control-1',
        action: 'stop',
      })
      return reply()
    },
  })
  try {
    expect(await client.changeEntry('stop', 'control-1')).toEqual({ ok: true, status: 200, data: receipt })
    reply = () => Response.json({ ...receipt, entry_mode: 'open' })
    expect(await client.changeEntry('stop', 'control-1')).toMatchObject({
      ok: false,
      code: 'outcome_uncertain',
      cause: 'invalid_response',
      recovery: { action: 'query_status' },
    })
    reply = () => Response.json({ detail: 'entry_control_unavailable' }, { status: 503 })
    expect(await client.changeEntry('stop', 'control-1')).toMatchObject({
      ok: false,
      code: 'outcome_uncertain',
      cause: 'unavailable',
      recovery: { action: 'query_status' },
    })
    expect(await client.changeEntry('stop', 'invalid/request')).toEqual({ ok: false, code: 'invalid_request' })
    expect(calls).toBe(3)
  } finally {
    client.close()
  }
})

test('keeps a filled reversal close separate from its pending entry', async () => {
  const receipt = {
    environment: 'testnet',
    session_id: 'fixture',
    request_id: 'cycle-1',
    outcome: 'awaiting_close',
    reason: null,
    native_request_id: 'strategy-close',
    command_id: 'close-id',
    command_state: 'filled',
    cumulative_filled: '0.001',
    reverse_entry: {
      native_request_id: 'strategy-reverse-entry',
      command_id: null,
      command_state: null,
      cumulative_filled: null,
    },
  } satisfies TestnetStrategyReceipt
  const client = createTestnetReadClient({
    ...options,
    fetch: async (input) => {
      expect(new URL(new Request(input).url).searchParams.get('request_id')).toBe(receipt.request_id)
      return Response.json(receipt)
    },
  })
  try {
    expect(await client.strategyReceipt(receipt.request_id)).toEqual({ ok: true, status: 200, data: receipt })
  } finally {
    client.close()
  }
})

test('matches the complete unique strategy choice set to the requested symbols', async () => {
  const choice = {
    symbol: 'BTCUSDT',
    candle_sha256: 'a'.repeat(64),
    window_end_ms: 1_728_000_000_000,
    funding_observed_at_ms: 1_728_000_000_010,
    funding_rate: 0.0001,
    regime: 'trend_up',
    reason: 'no_validated_strategy',
    strategy_id: null,
    strategy_version: null,
    evaluation_ref: null,
    signal_exposure: null,
  } satisfies TestnetStrategyPlan['choices'][number]
  const plan: TestnetStrategyPlan = {
    environment: 'testnet',
    session_id: 'fixture',
    as_of_ms: 1_728_000_000_011,
    entry_revision: 0,
    reconciliation_revision: 2,
    generation: 1,
    choices: [choice, { ...choice, symbol: 'ETHUSDT' }],
    changes: [],
    gross_exposure: 0,
    turnover: 0,
    warnings: [],
  }
  let payload = plan
  let calls = 0
  const client = createTestnetReadClient({
    ...options,
    fetch: async (input) => {
      calls++
      const query = new URL(new Request(input).url).searchParams
      expect(query.getAll('symbol')).toEqual(['ETHUSDT', 'BTCUSDT'])
      return Response.json(payload)
    },
  })
  try {
    expect(await client.strategyPlan(['ETHUSDT', 'BTCUSDT'])).toMatchObject({ ok: true, data: plan })
    const regimeEvidence: NonNullable<TestnetStrategyPlan['choices'][number]['regime_evidence']> = {
      method: 'closed_bar_v2',
      candle_sha256: choice.candle_sha256,
      window_end_ms: choice.window_end_ms,
      quote_observed_at_ms: plan.as_of_ms - 1,
      mark_observed_at_ms: plan.as_of_ms - 1,
      trend_score: 0.1,
      volatility: 0.01,
      sample_size: 21,
      latest_log_return: 0.01,
      median_prior_range: 0.009,
      spread_bps: 31,
      top_of_book_minimum_multiple: 50,
      mark_mid_gap_bps: 2,
    }
    const abstention: TestnetStrategyPlan['choices'][number] = {
      ...choice,
      regime: 'abnormal_liquidity',
      reason: 'regime_wide_spread',
      regime_evidence: regimeEvidence,
    }
    payload = { ...plan, choices: [abstention, { ...choice, symbol: 'ETHUSDT' }] }
    expect(await client.strategyPlan(['ETHUSDT', 'BTCUSDT'])).toMatchObject({ ok: true, data: payload })
    payload = {
      ...plan,
      choices: [
        { ...abstention, regime_evidence: { ...regimeEvidence, spread_bps: -1 } },
        { ...choice, symbol: 'ETHUSDT' },
      ],
    }
    expect(await client.strategyPlan(['ETHUSDT', 'BTCUSDT'])).toMatchObject({ ok: false, code: 'invalid_response' })
    payload = { ...plan, choices: [choice, choice] }
    expect(await client.strategyPlan(['ETHUSDT', 'BTCUSDT'])).toMatchObject({ ok: false, code: 'invalid_response' })
    expect(await client.strategyPlan(['ALTUSDT', 'ALTUSDT'])).toMatchObject({ ok: false, code: 'invalid_request' })
    expect(calls).toBe(4)
  } finally {
    client.close()
  }
})
