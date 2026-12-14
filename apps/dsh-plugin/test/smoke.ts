/**
 * Node smoke test for the plugin's pure modules and the public Bybit client.
 * Run from the bundle directory: `node test/smoke.ts`
 * It never touches credentials or places orders.
 */
import assert from 'node:assert/strict'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { BybitClient, BybitError, formatQuantity, normalizeInterval, MARKET_ENDPOINTS } from '../dist/lib/bybit.js'
import { evaluateStrategy, rsi, runBacktest, sma } from '../dist/lib/strategies.js'
import { createStore } from '../dist/lib/state.js'
import { paperBuy, paperSell, paperStatus } from '../dist/lib/paper.js'
import type { StrategyName } from '../src/lib/strategies.js'
import { InvalidBybitReadResponse } from '../dist/lib/bybit-read-wire.js'

let passed = 0
const check = (label: string, fn: () => void): void => {
  fn()
  passed += 1
  console.log(`ok ${label}`)
}

check('interval normalisation', () => {
  assert.equal(normalizeInterval('1h'), '60')
  assert.equal(normalizeInterval('1d'), 'D')
  assert.equal(normalizeInterval(undefined), '60')
  assert.throws(() => normalizeInterval('7m'))
})

check('testnet market endpoint selection', () => {
  const client = new BybitClient({ env: 'testnet', marketEndpoint: MARKET_ENDPOINTS.testnet })
  assert.equal(client.marketBase, 'https://api-testnet.bybit.com')
  assert.equal(client.tradingBase, 'https://api-testnet.bybit.com')
})

check('quantity formatting follows the step', () => {
  assert.equal(formatQuantity(0.012345, '0.001'), '0.012')
  assert.equal(formatQuantity(1.5, '1'), '1')
})

check('indicators are aligned', () => {
  const values = [1, 2, 3, 4, 5, 6]
  const average = sma(values, 3)
  assert.ok(Number.isNaN(average[1]))
  assert.equal(average[2], 2)
  assert.equal(average[5], 5)
  const strength = rsi(
    values.map((value) => value * 10),
    3,
  )
  assert.equal(strength[3], 100)
})

check('backtest on a synthetic trend', () => {
  const bars = Array.from({ length: 120 }, (_, index) => {
    const price = 100 + index * 0.8 + Math.sin(index / 4) * 3
    return { t: index * 3_600_000, o: price, h: price + 1, l: price - 1, c: price, v: 100 }
  })
  const { targets, detail, summary } = evaluateStrategy(bars, { strategy: 'ma_cross', params: { fast: 5, slow: 20 } })
  assert.equal(targets.length, bars.length)
  assert.ok(detail.fastSma !== null && detail.fastSma !== undefined && detail.fastSma > 0)
  assert.ok(summary.includes('fast 5'))
  const result = runBacktest(bars, targets, { feeBps: 6, slippageBps: 2, barMs: 3_600_000 })
  assert.equal(result.metrics.bars, 120)
  assert.ok(result.metrics.totalReturnPct > 0, 'a rising series should make the long-only strategy money')
  assert.ok(result.curve.length <= 120)
  assert.ok(result.metrics.maxDrawdownPct >= 0)
})

check('trade pnl matches the price move', () => {
  const closes = []
  for (let index = 0; index < 40; index += 1) closes.push(100 + index)
  for (let index = 0; index < 40; index += 1) closes.push(139 - index)
  for (let index = 0; index < 40; index += 1) closes.push(100 + index * 0.5)
  const bars = closes.map((price, index) => ({
    t: index * 3_600_000,
    o: price,
    h: price + 0.5,
    l: price - 0.5,
    c: price,
    v: 1,
  }))
  const { targets } = evaluateStrategy(bars, { strategy: 'ma_cross', params: { fast: 3, slow: 8 } })
  const result = runBacktest(bars, targets, { feeBps: 6, slippageBps: 2 })
  assert.ok(result.metrics.exposurePct > 0 && result.metrics.exposurePct <= 100)
  assert.ok(result.metrics.trades >= 1)
  for (const trade of result.trades) {
    const move = trade.exitPrice - trade.entryPrice
    if (Math.abs(move) < trade.entryPrice * 0.01) continue
    assert.equal(
      Math.sign(trade.pnlPct),
      Math.sign(move),
      `trade ${trade.entryPrice} -> ${trade.exitPrice} reported ${trade.pnlPct}%`,
    )
  }
})

check('breakout and RSI strategies run', () => {
  const bars = Array.from({ length: 90 }, (_, index) => {
    const price = 50 + (index % 12)
    return { t: index * 60_000, o: price, h: price + 0.5, l: price - 0.5, c: price, v: 10 }
  })
  for (const strategy of ['rsi_reversion', 'breakout'] satisfies StrategyName[]) {
    const { targets } = evaluateStrategy(bars, { strategy, params: {} })
    const result = runBacktest(bars, targets, { barMs: 60_000 })
    assert.ok(Number.isFinite(result.metrics.totalReturnPct))
  }
})

check('paper book buy, sell, reset', () => {
  const directory = mkdtempSync(join(tmpdir(), 'bybit-quant-'))
  try {
    const store = createStore({ file: join(directory, 'state.json'), startingBalance: 1000 })
    const buy = store.mutate((state) =>
      paperBuy({ state, category: 'linear', symbol: 'BTCUSDT', price: 100, notionalUsd: 100 }),
    )
    assert.equal(buy.quantity, 1)
    let status = paperStatus(store.get(), { 'linear:BTCUSDT': 110 })
    assert.ok(status.equityUsd > 1000)
    assert.equal(status.positions.length, 1)
    const sell = store.mutate((state) => paperSell({ state, category: 'linear', symbol: 'BTCUSDT', price: 110 }))
    assert.ok(sell.realizedPnlUsd > 0)
    status = paperStatus(store.get(), {})
    assert.equal(status.positions.length, 0)
    assert.ok(status.balanceUsd > 1000)
    store.mutate((state) => {
      state.paper.balance = 1000
    })
    assert.throws(() =>
      store.mutate((state) => paperBuy({ state, category: 'linear', symbol: 'ETHUSDT', price: 10, notionalUsd: 5000 })),
    )
  } finally {
    rmSync(directory, { recursive: true, force: true })
  }
})

console.log(`\n${passed} checks passed\n`)

// An optional run may skip an observed access failure, never a successful-but-invalid response.
const required = process.env.BYBIT_QUANT_REQUIRE_PUBLIC_TESTNET === '1'
const client = new BybitClient({ env: 'testnet', marketEndpoint: MARKET_ENDPOINTS.testnet })
const endpoints = {
  ticker: '/v5/market/tickers',
  klines: '/v5/market/kline',
  instrument: '/v5/market/instruments-info',
  orderbook: '/v5/market/orderbook',
  funding: '/v5/market/funding/history',
} as const
const temporaryHttp = new Set([403, 408, 429, 502, 503, 504])
class InvalidPublicData extends Error {}
const positive = (value: number) => Number.isFinite(value) && value > 0
const clock = (value: number) => Number.isSafeInteger(value) && value > 0

async function step<T>(operation: keyof typeof endpoints, read: () => Promise<T>, valid: (value: T) => boolean) {
  try {
    const value = await read()
    if (!valid(value)) throw new InvalidPublicData()
    console.log(`public_testnet operation=${operation} status=passed`)
    return true
  } catch (error: unknown) {
    const failure = error instanceof BybitError ? error : undefined
    const http = failure?.status
    const retCode = failure?.retCode
    const fixedRead = failure?.endpoint === endpoints[operation]
    const noResponse = fixedRead && http === undefined && retCode === undefined
    const accessFailure = fixedRead && http !== undefined && temporaryHttp.has(http) && retCode === undefined
    const skip = !required && (noResponse || accessFailure)
    const category = noResponse
      ? 'no_http_response'
      : accessFailure
        ? 'temporary_http_access'
        : retCode !== undefined
          ? 'venue_error'
          : error instanceof InvalidPublicData
            ? 'invalid_data'
            : error instanceof InvalidBybitReadResponse || http === 200
              ? 'invalid_response'
              : http !== undefined
                ? 'http_failure'
                : 'unclassified_error'
    const numericHttp =
      Number.isInteger(http) && http !== undefined && http >= 100 && http <= 599 ? ` http=${http}` : ''
    const numericCode =
      Number.isSafeInteger(retCode) && retCode !== undefined && Math.abs(retCode) <= 999_999
        ? ` retCode=${retCode}`
        : ''
    console.log(
      `public_testnet operation=${operation} status=${skip ? 'skipped' : 'failed'} category=${category}${numericHttp}${numericCode}`,
    )
    console.log(
      `public_testnet status=${skip ? 'skipped' : 'failed'} category=${noResponse || accessFailure ? 'request_unavailable' : category}`,
    )
    if (!skip) process.exitCode = 1
    return false
  }
}

async function publicChecks() {
  if (
    !(await step(
      'ticker',
      () => client.ticker({ category: 'linear', symbol: 'BTCUSDT' }),
      (ticker) =>
        ticker.symbol === 'BTCUSDT' &&
        ticker.category === 'linear' &&
        positive(ticker.last) &&
        positive(ticker.high24h) &&
        positive(ticker.low24h) &&
        ticker.high24h >= ticker.low24h &&
        positive(ticker.bid) &&
        positive(ticker.ask) &&
        ticker.ask >= ticker.bid &&
        Number.isFinite(ticker.volume24h) &&
        ticker.volume24h >= 0 &&
        clock(ticker.time),
    ))
  )
    return
  if (
    !(await step(
      'klines',
      () => client.klines({ category: 'linear', symbol: 'BTCUSDT', interval: '60', limit: 50 }),
      (bars) =>
        bars.length === 50 &&
        bars.every(
          (bar, index) =>
            clock(bar.t) &&
            (index === 0 || bars[index - 1]!.t < bar.t) &&
            [bar.o, bar.h, bar.l, bar.c].every(positive) &&
            bar.h >= Math.max(bar.o, bar.c) &&
            bar.l <= Math.min(bar.o, bar.c) &&
            bar.h >= bar.l &&
            Number.isFinite(bar.v) &&
            bar.v >= 0,
        ),
    ))
  )
    return
  if (
    !(await step(
      'instrument',
      () => client.instrument({ category: 'linear', symbol: 'BTCUSDT' }),
      (instrument) =>
        instrument.symbol === 'BTCUSDT' &&
        instrument.category === 'linear' &&
        instrument.baseCoin === 'BTC' &&
        instrument.quoteCoin === 'USDT' &&
        positive(Number(instrument.qtyStep)) &&
        positive(Number(instrument.tickSize)) &&
        positive(instrument.minOrderQty) &&
        (instrument.minNotionalUsd === undefined || positive(instrument.minNotionalUsd)),
    ))
  )
    return
  if (
    !(await step(
      'orderbook',
      () => client.orderbook({ category: 'linear', symbol: 'BTCUSDT', limit: 3 }),
      (book) =>
        book.symbol === 'BTCUSDT' &&
        book.category === 'linear' &&
        clock(book.time) &&
        book.bids.length === 3 &&
        book.asks.length === 3 &&
        [...book.bids, ...book.asks].every(([price, quantity]) => positive(price) && positive(quantity)) &&
        book.bids.every(([price], index) => index === 0 || book.bids[index - 1]![0] > price) &&
        book.asks.every(([price], index) => index === 0 || book.asks[index - 1]![0] < price) &&
        book.bids[0]![0] < book.asks[0]![0],
    ))
  )
    return
  if (
    !(await step(
      'funding',
      () => client.funding({ category: 'linear', symbol: 'BTCUSDT', limit: 2 }),
      (funding) =>
        funding.length > 0 &&
        funding.length <= 2 &&
        funding.every((row) => row.symbol === 'BTCUSDT' && Number.isFinite(row.ratePct) && clock(row.time)),
    ))
  )
    return
  console.log('public_testnet status=passed category=validated_public_responses')
}
await publicChecks()
