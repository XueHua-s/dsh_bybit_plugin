import { atr, volRegime } from './ai-market.js'
import type { BybitClient } from './bybit.js'
import { intervalMs } from './bybit-format.js'
import type { Category } from './bybit-types.js'
import { InvalidBybitReadResponse } from './bybit-read-wire.js'
import { round } from './numeric.js'
import { adx, donchian } from './signals.js'

export const analysisIntervals = ['15', '60', '240', 'D'] as const
export type AnalysisInterval = (typeof analysisIntervals)[number]
type MarketReads = BybitClient['marketReads']
type Series = Awaited<ReturnType<MarketReads['kline']>>['candles']
type OrderBook = Awaited<ReturnType<MarketReads['orderbook']>>
type BookFailure = { failure: 'invalid' | 'unavailable' }

const barLimit = 101
const sampleMinimum = 80
const bookLimit = 10
const maxBookAgeMs = 30_000

function candleSnapshot(series: Series, asOfMs: number, interval: AnalysisInterval) {
  const step = intervalMs(interval)
  const expectedLastMs = Math.floor(asOfMs / step) * step - step
  const closed = series.filter((bar) => bar.startMs <= expectedLastMs)
  const last = closed.at(-1)
  const window = {
    count: closed.length,
    firstStartMs: closed[0]?.startMs ?? null,
    lastCloseMs: last === undefined ? null : last.startMs + step,
  }
  if (last === undefined) return { status: 'insufficient_history', window, bars: null } as const
  if (last.startMs !== expectedLastMs) return { status: 'stale', window, bars: null } as const
  if (series.some((bar) => bar.startMs % step !== 0 || bar.startMs > expectedLastMs + step)) {
    return { status: 'invalid_bars', window, bars: null } as const
  }
  if (closed.some((bar, index) => index > 0 && bar.startMs - (closed[index - 1]?.startMs ?? 0) !== step)) {
    return { status: 'gapped', window, bars: null } as const
  }
  const bars = closed.map((bar) => ({
    t: bar.startMs,
    o: Number(bar.open),
    h: Number(bar.high),
    l: Number(bar.low),
    c: Number(bar.close),
    v: Number(bar.volume),
  }))
  if (bars.some((bar) => bar.h < Math.max(bar.o, bar.c, bar.l) || bar.l > Math.min(bar.o, bar.c))) {
    return { status: 'invalid_bars', window, bars: null } as const
  }
  if (bars.length < sampleMinimum) return { status: 'insufficient_history', window, bars: null } as const
  return { status: 'ready', window, bars, lastClose: last.close } as const
}

const unavailableBook = { spreadBps: null, imbalancePct: null, bidSize: null, askSize: null } as const

function liquidity(snapshot: OrderBook | BookFailure, asOfMs: number) {
  if ('failure' in snapshot) return { ...unavailableBook, status: snapshot.failure, timeMs: null } as const
  const { bids, asks, timeMs } = snapshot
  const unavailable = { ...unavailableBook, timeMs }
  if (timeMs > asOfMs + 2_000) return { ...unavailable, status: 'invalid' } as const
  if (asOfMs - timeMs > maxBookAgeMs) return { ...unavailable, status: 'stale' } as const
  const bestBid = Number(bids[0]?.price ?? 0)
  const bestAsk = Number(asks[0]?.price ?? 0)
  const unorderedBids = bids.some((row, i) => i > 0 && Number(row.price) >= Number(bids[i - 1]?.price))
  const unorderedAsks = asks.some((row, i) => i > 0 && Number(row.price) <= Number(asks[i - 1]?.price))
  if (unorderedBids || unorderedAsks || (bestBid > 0 && bestAsk > 0 && bestAsk <= bestBid)) {
    return { ...unavailable, status: 'invalid' } as const
  }
  if (bids.length === 0 && asks.length === 0) return { ...unavailable, status: 'empty' } as const
  const bidSize = bids.reduce((sum, row) => sum + Number(row.size), 0)
  const askSize = asks.reduce((sum, row) => sum + Number(row.size), 0)
  const imbalance = ((bidSize - askSize) / (bidSize + askSize)) * 100
  const spread = bestBid > 0 && bestAsk > 0 ? ((bestAsk - bestBid) / ((bestBid + bestAsk) / 2)) * 10_000 : null
  return {
    status: spread === null || spread >= 25 || Math.abs(imbalance) >= 95 ? 'abnormal' : 'normal',
    timeMs,
    spreadBps: spread === null ? null : round(spread, 3),
    imbalancePct: round(imbalance, 3),
    bidSize,
    askSize,
  } as const
}

function classify(snapshot: ReturnType<typeof candleSnapshot>, book: ReturnType<typeof liquidity>) {
  const bars = snapshot.bars
  if (bars === null) {
    return {
      trend: 'unknown',
      volatility: 'unknown',
      breakout: 'unknown',
      pressure: 'unknown',
      adx: null,
      plusDi: null,
      minusDi: null,
      atrPct: null,
      atrRatio: null,
      latestReturnPct: null,
    } as const
  }
  const direction = adx(bars)
  const trend =
    direction === null
      ? 'unknown'
      : !direction.trending || direction.plusDi === direction.minusDi
        ? 'range'
        : direction.plusDi > direction.minusDi
          ? 'bull'
          : 'bear'
  const mostRecent = bars[bars.length - 1]
  const previous = bars[bars.length - 2]
  if (mostRecent === undefined || previous === undefined) throw new Error('missing classified bars')
  const latestReturnPct = (mostRecent.c / previous.c - 1) * 100
  const priorAtrPct = (atr(bars.slice(0, -1)) / previous.c) * 100
  const baselineAvailable = atr(bars.slice(0, -9)) > 0
  const volatility = baselineAvailable ? volRegime(bars) : { regime: 'unknown', ratio: null }
  const shock = Math.abs(latestReturnPct) >= Math.max(1.5, 3 * priorAtrPct)
  const pressure = !shock
    ? 'normal'
    : volatility.regime === 'high' || book.status === 'abnormal'
      ? 'elevated'
      : book.status === 'normal' && volatility.regime !== 'unknown'
        ? 'normal'
        : 'unknown'
  return {
    trend,
    volatility: volatility.regime,
    breakout: donchian(bars)?.breakout ?? 'unknown',
    pressure,
    adx: direction?.adx ?? null,
    plusDi: direction?.plusDi ?? null,
    minusDi: direction?.minusDi ?? null,
    atrPct: round((atr(bars) / mostRecent.c) * 100, 3),
    atrRatio: volatility.ratio,
    latestReturnPct: round(latestReturnPct, 4),
  } as const
}

export async function researchMarketSnapshot(
  market: MarketReads,
  scope: { symbol: string; category: Category },
  interval: AnalysisInterval,
  signal?: AbortSignal,
) {
  const { serverTimeMs } = await market.connection(signal)
  const [candles, book] = await Promise.all([
    market.kline(scope, interval, barLimit, signal),
    market.orderbook(scope, bookLimit, signal).catch((error: unknown): BookFailure => ({
      failure: error instanceof InvalidBybitReadResponse ? 'invalid' : 'unavailable',
    })),
  ])
  signal?.throwIfAborted()
  const snapshot = candleSnapshot(candles.candles, serverTimeMs, interval)
  const orderBook = liquidity(book, serverTimeMs)
  return {
    asOfMs: serverTimeMs,
    status: snapshot.status,
    window: snapshot.window,
    orderBook,
    close: snapshot.bars === null ? null : snapshot.lastClose,
    regime: { ...classify(snapshot, orderBook), liquidity: orderBook.status },
  }
}
