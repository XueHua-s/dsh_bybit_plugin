import assert from 'node:assert/strict'
import type { TestnetStrategyPerformance } from '@bybit-quant/quant-api-client'
import { strategyExecutionDetails } from '../src/client-strategy-execution.ts'
import { strategyPerformancePanel } from '../src/client-strategy-performance.ts'
import { enStrategyCenter } from '../src/client-strategy-strings.ts'
import { strategyCenter } from '../src/client-strategy-center.ts'
import { browserStatusHarness } from './client-fixtures.ts'

const t = (key: string) => enStrategyCenter[key as keyof typeof enStrategyCenter] ?? key
const fetchBefore = globalThis.fetch
const ref = { strategy_id: 'sma_cross', version: '0.1.0' }
const time = Date.now()
const plan = {
  generation: 7,
  entry_revision: 5,
  reversal: null,
  receipt: {
    session_id: 'mock-owner',
    request_id: 'held-position',
    outcome: 'handed_off',
    command_state: 'filled',
    reverse_entry: null,
    reason: null,
  },
  initial: {
    as_of_ms: time,
    targets: [
      {
        symbol: 'BTCUSDT',
        strategy: ref,
        selection_reason: 'highest_validated_score',
        current_exposure: 0.2,
        target_exposure: 0.1,
        adjustment: {
          reason: 'applied',
          increase_scale_bps: 5000,
          parameter_variant: { revision: 2, evaluation_sha256: 'd'.repeat(64) },
        },
      },
    ],
  },
}
const result = (generation: number, grant: boolean) => ({
  view: 'index',
  catalog: { ok: true, data: { strategies: [], datasets: [] } },
  candidates: { ok: true, data: { items: [] } },
  activations: {
    ok: true,
    data: {
      session_id: 'mock-owner',
      generation,
      entry_revision: 5,
      active: generation === 7 ? [{ symbol: 'BTCUSDT', strategy: ref, expires_at_ms: time + 60_000 }] : [],
    },
  },
  native: {
    ok: true,
    data: {
      session_id: 'mock-owner',
      generation,
      entry_revision: 5,
      strategy_grant_active: grant,
      authorized: grant ? [{ symbol: 'BTCUSDT', ...ref }] : [],
      transitions: [plan],
    },
  },
})
const view = browserStatusHarness((runtime) => {
  const Component = strategyCenter(runtime)
  return () => Component({ t })
}, enStrategyCenter.strategyReload)

try {
  function refresh() {
    const button = view.inspect().find((item) => item.type === 'button')
    const click = button?.props.onClick as (() => void) | undefined
    assert.ok(click)
    click()
    view.render()
  }
  const disclosure = view.inspect().find((item) => item.props.className === 'bq-card bq-strategy-center')
  const toggle = disclosure?.props.onToggle as ((event: unknown) => void) | undefined
  assert.ok(toggle)
  toggle({ currentTarget: { open: true } })
  view.render()
  assert.equal(view.requests[0]?.input, '/api/bybit-quant/strategy-center')
  view.requests[0]!.respond(result(7, true))
  await view.settle()
  assert.ok(view.summary().includes('Latest selection in the active grant'))
  assert.ok(!view.summary().includes('The active grant has no recorded plan yet.'))
  assert.ok(view.summary().includes('20.00%') && view.summary().includes('10.00%'))
  assert.ok(view.summary().includes(enStrategyCenter.strategyAdjustment_applied))
  assert.ok(
    view.summary().includes('50.00%') && view.summary().includes(`${enStrategyCenter.strategyParameterReview} 2`),
  )
  assert.ok(view.summary().includes(enStrategyCenter.strategyPinnedUntil))
  assert.ok(!view.summary().includes(enStrategyCenter.strategyAutomatic))
  refresh()
  view.requests.at(-1)!.respond(result(8, true))
  await view.settle()
  assert.ok(view.summary().includes('The active grant has no recorded plan yet.'))
  assert.ok(view.summary().includes('Strategy transition records'))
  assert.ok(view.summary().includes(enStrategyCenter.strategyAutomatic))
  refresh()
  view.requests.at(-1)!.respond({ ...result(8, true), activations: result(7, true).activations })
  await view.settle()
  assert.ok(view.summary().includes(enStrategyCenter.strategyUnavailable))
  assert.ok(!view.summary().includes(enStrategyCenter.strategyPinnedUntil))
  refresh()
  view.requests.at(-1)!.respond(result(8, false))
  await view.settle()
  assert.ok(view.summary().includes('No strategy execution grant is currently active.'))
  assert.ok(!view.summary().includes('Latest selection in the active grant'))
  assert.ok(!view.summary().includes(enStrategyCenter.strategyPinned))

  const venueRef = { strategy_id: 'funding_basis', version: '0.1.0' }
  const venue = {
    kind: 'market_events',
    dataset_version: 'btc-market-fixture',
    symbol: 'BTCUSDT',
    strategy_ids: ['funding_basis'],
  }
  const candle = { dataset_version: 'btc-hourly-fixture', symbol: 'BTCUSDT' }
  const venueDetail = {
    ...venueRef,
    current_status: 'research',
    validation_status: 'not_started',
    license: 'MIT',
    defaults: [],
  }
  const catalog = {
    ok: true,
    data: {
      strategies: [
        { ...ref, name: 'SMA', timeframes: ['1h'] },
        { ...venueRef, name: 'Funding basis', timeframes: ['1s'] },
      ],
      datasets: [candle, venue],
    },
  }
  refresh()
  view.requests.at(-1)!.respond({ ...result(8, false), catalog })
  await view.settle()
  function choose(index: number, value: string) {
    const select = view.inspect().filter((item) => item.type === 'select')[index]
    assert.ok(select)
    const change = select.props.onChange as (event: unknown) => void
    change({ target: { value } })
    view.render()
  }
  choose(0, 'funding_basis @ 0.1.0')
  assert.ok(view.summary().includes('btc-market-fixture'))
  assert.ok(!view.summary().includes('btc-hourly-fixture'))
  choose(1, venue.dataset_version)
  const version = {
    view: 'version',
    strategy: venueRef,
    dataset: venue.dataset_version,
    detail: { ok: true, data: venueDetail },
  }
  view.requests.at(-1)!.respond({ ...version, report: { ok: false, code: 'not_found' } })
  await view.settle()
  function runBacktest() {
    const run = view.inspect().find((item) => item.type === 'button' && item.props.children === 'Run backtest')
    assert.ok(run)
    const click = run.props.onClick as () => void
    click()
    click()
    view.render()
    const request = view.requests.at(-1)!
    assert.equal(request.init.method, 'POST')
    assert.equal(new Headers(request.init.headers).get('x-bybit-quant-action'), 'run-replay')
    assert.equal(view.requests.filter((row) => row.init.method === 'POST').at(-1), request)
    return request
  }
  const pending = runBacktest()
  assert.equal(view.requests.filter((row) => row.init.method === 'POST').length, 1)
  pending.respond({ ok: false, code: 'conflict' })
  await view.settle()
  assert.ok(view.summary().includes(enStrategyCenter.strategyBusy))
  const done = runBacktest()
  const report = {
    ok: true,
    data: {
      dataset: venue,
      replays: [
        {
          ...venueRef,
          engine_version: 'fixture',
          windows: [
            {
              artifact_sha256: 'fixture-window',
              phase: 'backtest',
              start_ms: 1700000001123,
              end_ms: 1700000013123,
              samples: 12,
              metrics: [
                { name: 'observation_expected_shortfall_95', value: 0.004 },
                { name: 'filled_orders', value: 3 },
              ],
            },
          ],
        },
      ],
    },
  }
  done.respond(report)
  await view.settle()
  const requests = view.requests.slice(view.requests.indexOf(done) + 1)
  assert.equal(requests.length, 2)
  for (const request of requests)
    request.respond(request.input.includes('?') ? { ...version, report } : { ...result(8, false), catalog })
  await view.settle()
  assert.ok(view.summary().includes('0.40%') && view.summary().includes('2023-11-14 22:13:21'))
  assert.ok(
    view.summary().includes(enStrategyCenter.strategyReportTail) &&
      !view.summary().includes(enStrategyCenter.strategyReportSharpe),
  )
  const cancelled = runBacktest()
  choose(0, 'sma_cross @ 0.1.0')
  assert.equal(cancelled.init.signal?.aborted, true)
  cancelled.respond(report)
  await view.settle()
  assert.ok(view.summary().includes('btc-hourly-fixture') && !view.summary().includes('0.40%'))

  const grid = { strategy_id: 'grid', version: '0.1.0' }
  const maker = { strategy_id: 'market_making', version: '0.1.0' }
  const tape = {
    kind: 'passive_tape',
    dataset_version: 'btc-passive-fixture',
    symbol: 'BTCUSDT',
    strategy_ids: ['grid', 'market_making'],
    archive_bytes_sha256: '0'.repeat(64),
    assumptions_sha256: '1'.repeat(64),
  }
  refresh()
  view.requests.at(-1)!.respond({
    ...result(8, false),
    catalog: {
      ok: true,
      data: {
        strategies: [grid, maker].map((row) => ({ ...row, name: row.strategy_id, timeframes: ['1s'] })),
        datasets: [candle, venue, tape],
      },
    },
  })
  await view.settle()
  choose(0, 'grid @ 0.1.0')
  assert.ok(view.summary().includes(enStrategyCenter.strategyPassiveTape))
  assert.ok(!view.summary().includes(venue.dataset_version))
  choose(1, tape.dataset_version)
  view.requests.at(-1)!.respond({
    ...version,
    strategy: grid,
    dataset: tape.dataset_version,
    detail: { ok: true, data: { ...venueDetail, ...grid } },
    report: { ok: false, code: 'not_found' },
  })
  await view.settle()
  const compare = view
    .inspect()
    .find((item) => item.type === 'button' && item.props.children === enStrategyCenter.strategyComparePassive)
  assert.ok(compare)
  const clickCompare = compare.props.onClick as () => void
  clickCompare()
  view.render()
  const request = view.requests.at(-1)!
  const query = new URL(request.input, 'http://dsh.internal').searchParams
  assert.equal(request.init.method, 'POST')
  assert.equal(query.get('strategy_id'), 'grid')
  assert.equal(query.get('compare_id'), 'market_making')
  assert.equal(query.get('compare_version'), '0.1.0')
  request.respond({
    ok: true,
    data: { dataset: tape, replays: [grid, maker].map((row) => ({ ...report.data.replays[0], ...row })) },
  })
  await view.settle()
  for (const row of [grid, maker]) {
    assert.ok(
      view.inspect().some((item) => item.props['aria-label'] === `Native backtest report · ${row.strategy_id} @ 0.1.0`),
    )
  }
  assert.ok(view.summary().includes(enStrategyCenter.strategyReportDepthSamples))
  assert.ok(view.summary().includes('2023-11-14 22:13:21.123'))

  const pairRef = { strategy_id: 'statistical_arbitrage', version: '0.1.0' }
  const pair = {
    ...tape,
    kind: 'paired_candles',
    dataset_version: 'btc-eth-fixture',
    hedge_symbol: 'ETHUSDT',
    strategy_ids: [pairRef.strategy_id],
  }
  refresh()
  view.requests.at(-1)!.respond({
    ...result(8, false),
    catalog: {
      ok: true,
      data: {
        strategies: [{ ...pairRef, name: 'Statistical arbitrage', timeframes: ['1h'] }],
        datasets: [candle, venue, pair],
      },
    },
  })
  await view.settle()
  choose(0, 'statistical_arbitrage @ 0.1.0')
  assert.ok(view.summary().includes('BTCUSDT ↔ ETHUSDT'))
  assert.ok(!view.summary().includes(candle.dataset_version))
  choose(1, pair.dataset_version)
  const pairReport = {
    ok: true,
    data: {
      dataset: pair,
      replays: [
        {
          ...pairRef,
          engine_version: 'fixture',
          windows: [
            {
              ...report.data.replays[0]!.windows[0],
              train_start_ms: 1_699_000_000_000,
              train_end_ms: 1_699_999_900_000,
              metrics: [
                { name: 'pair_qualified', value: true },
                { name: 'peak_hedge_residual_usdt', value: 2.43 },
                { name: 'terminal_imbalance', value: true },
              ],
            },
          ],
        },
      ],
    },
  }
  view.requests.at(-1)!.respond({
    ...version,
    strategy: pairRef,
    dataset: pair.dataset_version,
    detail: { ok: true, data: { ...venueDetail, ...pairRef } },
    report: pairReport,
  })
  await view.settle()
  for (const text of [
    enStrategyCenter.strategyReportPairFit,
    enStrategyCenter.strategyReportCalibration,
    enStrategyCenter.strategyReportResidual,
    enStrategyCenter.strategyReportTerminalImbalance,
    enStrategyCenter.strategyPairQualified,
    enStrategyCenter.strategyPairImbalanced,
    '2.430',
  ])
    assert.ok(view.summary().includes(text))
  runBacktest()
  toggle({ currentTarget: { open: false } })
  view.render()
  assert.equal(view.requests.at(-1)?.init.signal?.aborted, true)
  console.log(
    'ok strategy center: protected history, compatible event archive selection, replay and stale-result isolation',
  )
} finally {
  view.unmount()
  globalThis.fetch = fetchBefore
}

const executionView = browserStatusHarness((runtime) => {
  const Component = strategyExecutionDetails(runtime, async (path, signal) => (await fetch(path, { signal })).json())
  return () => Component({ requestId: 'held-position', t })
}, enStrategyCenter.strategyExecutionDetails)
try {
  const disclosure = executionView.inspect().find((item) => item.type === 'details')
  const toggle = disclosure?.props.onToggle as ((event: unknown) => void) | undefined
  assert.ok(toggle)
  assert.equal(executionView.requests.length, 0)
  toggle({ currentTarget: { open: true } })
  executionView.render()
  const expected = '/api/bybit-quant/strategy-center?execution_request=held-position'
  assert.equal(executionView.requests[0]?.input, expected)
  assert.ok(executionView.summary().includes(enStrategyCenter.strategyExecutionLoading))
  executionView.requests[0]!.respond({
    view: 'execution',
    request_id: 'held-position',
    evidence: {
      ok: true,
      data: {
        legs: [
          {
            command_id: 'reduction',
            symbol: 'BTCUSDT',
            strategy: ref,
            side: 'sell',
            filled_quantity: '0.5',
            average_fill_price: '100',
            reference_mid_usdt: '101',
            fee_usdt: null,
            slippage_bps: '99.00990099',
          },
        ],
      },
    },
  })
  await executionView.settle()
  assert.ok(executionView.summary().includes(enStrategyCenter.strategyExecutionSell))
  assert.ok(executionView.summary().includes(enStrategyCenter.strategyExecutionUnknown))
  assert.ok(executionView.summary().includes('99.00990099'))
  toggle({ currentTarget: { open: false } })
  executionView.render()
  assert.equal(executionView.requests[0]!.init.signal?.aborted, true)
} finally {
  executionView.unmount()
  globalThis.fetch = fetchBefore
}

const performanceView = browserStatusHarness((runtime) => {
  const Component = strategyPerformancePanel(runtime, async (path, signal) => (await fetch(path, { signal })).json())
  return () => Component({ initialSymbol: 'BTCUSDT', t })
}, enStrategyCenter.strategyPerformanceRead)
try {
  assert.equal(performanceView.requests.length, 0)
  const form = performanceView.inspect().find((item) => item.type === 'form')
  const submit = form?.props.onSubmit as ((event: { preventDefault(): void }) => void) | undefined
  assert.ok(submit)
  submit({ preventDefault() {} })
  performanceView.render()
  const request = performanceView.requests[0]!
  const params = new URL(request.input, 'http://localhost').searchParams
  assert.equal(params.get('performance_symbol'), 'BTCUSDT')
  const start = Number(params.get('start_ms'))
  const end = Number(params.get('end_ms'))
  assert.equal(end - start, 86_400_000)
  const performance: TestnetStrategyPerformance = {
    environment: 'testnet',
    source: 'signed_position_ledger',
    session_id: 'fixture',
    symbol: 'BTCUSDT',
    start_ms: start,
    end_ms: end,
    covered_ms: 21_600_000,
    gap_count: 1,
    read_limit_reached: false,
    open_position_seen: false,
    unattributed_closures: 1,
    ambiguous_movements: 0,
    closed_positions_omitted: 0,
    closed_positions: [
      {
        strategy: ref,
        evaluation_ref: 'sha256:' + 'f'.repeat(64),
        opening_request_id: 'opening',
        side: 'long',
        opened_at_ms: start + 1,
        closed_at_ms: start + 1000,
        first_revision: 2,
        confirmed_revision: 5,
        gross_pnl_usdt: '3',
        funding_usdt: '-0.05',
        fees_usdt: '0.049',
        net_pnl_usdt: '2.901',
        mark_samples: 0,
        sampled_drawdown_usdt: null,
      },
    ],
  }
  request.respond({ view: 'performance', performance: { ok: true, data: performance } })
  await performanceView.settle()
  for (const value of ['2.901', '-0.05', 'Unknown', 'Coverage gaps 1', 'Unattributed closures 1'])
    assert.ok(performanceView.summary().includes(value))
} finally {
  performanceView.unmount()
  globalThis.fetch = fetchBefore
}
