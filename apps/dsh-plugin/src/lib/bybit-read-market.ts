import {
  choice,
  clock,
  decimal,
  list,
  pageCursor,
  product,
  productResult,
  quantity,
  record,
  requireWire,
  token,
} from './bybit-read-wire.js'
import type { Page, Product, ReadRequest } from './bybit-read-wire.js'

export const instrumentStatuses = ['PreLaunch', 'PendingOpen', 'Trading', 'Delivering', 'Settling', 'Closed'] as const
export const contractTypes = ['LinearPerpetual', 'LinearFutures'] as const
const futuresSymbol = /^(?=[A-Z0-9-]{1,32}$)[A-Z0-9]+(?:-[A-Z0-9]+)?$/u
type Symbol = Product & { symbol: string }

function instrument(value: unknown, scope: Product) {
  const linear = scope.category === 'linear'
  const contractType = linear ? choice(record(value).contractType, contractTypes) : null
  // Dated linear futures share the venue page with perpetuals, but their symbols include the expiry suffix.
  const { row, symbol } = product(value, scope, contractType === 'LinearFutures' ? futuresSymbol : undefined)
  const lot = record(row.lotSizeFilter)
  const price = record(row.priceFilter)
  return {
    symbol,
    baseCoin: token(row.baseCoin),
    quoteCoin: token(row.quoteCoin),
    status: choice(row.status, instrumentStatuses),
    contractType,
    qtyStep: quantity(linear ? lot.qtyStep : lot.basePrecision, false),
    tickSize: quantity(price.tickSize, false),
    minOrderQty: lot.minOrderQty === undefined ? null : quantity(lot.minOrderQty),
    minOrderAmount: linear
      ? lot.minNotionalValue === undefined
        ? null
        : quantity(lot.minNotionalValue)
      : quantity(lot.minOrderAmt),
  }
}

function single(value: unknown) {
  const rows = list(value, 1)
  requireWire(rows.length === 1)
  return rows[0]
}

function optionalQuote(value: unknown): string | null {
  return value === undefined || value === '' ? null : quantity(value)
}

export function createBybitMarketReads(read: ReadRequest) {
  return {
    async connection(signal?: AbortSignal) {
      const result = record(await read('/v5/market/time', {}, signal))
      const nanos = token(result.timeNano, /^\d{1,21}$/)
      const serverTimeMs = clock(Number(BigInt(nanos) / 1_000_000n))
      requireWire(Math.floor(serverTimeMs / 1000) === clock(result.timeSecond))
      return { serverTimeMs }
    },

    async instruments(scope: Product & Page & { baseCoin?: string | undefined }, signal?: AbortSignal) {
      const { limit, cursor, baseCoin, ...query } = scope
      // V5 spot has neither a venue page cap nor a continuation cursor.
      const linear = scope.category === 'linear'
      const result = productResult(
        await read('/v5/market/instruments-info', linear ? { ...query, baseCoin, limit, cursor } : query, signal),
        scope,
      )
      const seen = new Set<string>()
      const instruments = list(result.list, scope.symbol !== undefined ? 1 : linear ? limit : 3000)
        .map((value) => {
          const row = instrument(value, scope)
          requireWire((!linear || baseCoin === undefined || row.baseCoin === baseCoin) && !seen.has(row.symbol))
          seen.add(row.symbol)
          return row
        })
        .filter((row) => baseCoin === undefined || row.baseCoin === baseCoin)
      const nextCursor = !linear && result.nextPageCursor === undefined ? null : pageCursor(result.nextPageCursor)
      requireWire(linear || nextCursor === null)
      requireWire(nextCursor === null || nextCursor !== cursor)
      return {
        instruments: instruments.slice(0, limit),
        nextCursor,
        returned: Math.min(limit, instruments.length),
        truncated: instruments.length > limit,
      }
    },

    async recentTrades(scope: Symbol, limit: number, signal?: AbortSignal) {
      const result = productResult(await read('/v5/market/recent-trade', { ...scope, limit }, signal), scope)
      const seen = new Set<string>()
      const trades = list(result.list, limit)
        .map((value) => {
          const { row } = product(value, scope)
          const executionId = token(row.execId, /^[A-Za-z0-9_-]{1,128}$/u)
          requireWire(!seen.has(executionId))
          seen.add(executionId)
          return {
            executionId,
            timeMs: clock(row.time),
            takerSide: choice(row.side, ['Buy', 'Sell'] as const),
            price: quantity(row.price, false),
            size: quantity(row.size, false),
            crossSequence: row.seq === undefined ? null : token(row.seq, /^[0-9]{1,32}$/u),
          }
        })
        .sort((left, right) => right.timeMs - left.timeMs)
      return { trades }
    },

    async ticker(scope: Symbol, signal?: AbortSignal) {
      const result = productResult(await read('/v5/market/tickers', scope, signal), scope)
      const { row } = product(single(result.list), scope)
      return {
        lastPrice: quantity(row.lastPrice, false),
        previous24hPrice: optionalQuote(row.prevPrice24h),
        high24h: optionalQuote(row.highPrice24h),
        low24h: optionalQuote(row.lowPrice24h),
        volume24h: quantity(row.volume24h),
        turnover24h: quantity(row.turnover24h),
        bestBid: optionalQuote(row.bid1Price),
        bestAsk: optionalQuote(row.ask1Price),
        markPrice: optionalQuote(row.markPrice),
        indexPrice: optionalQuote(row.indexPrice),
        fundingRate: row.fundingRate === undefined || row.fundingRate === '' ? null : decimal(row.fundingRate),
        openInterest: optionalQuote(row.openInterest),
      }
    },

    async kline(scope: Symbol, interval: string, limit: number, signal?: AbortSignal) {
      const result = productResult(await read('/v5/market/kline', { ...scope, interval, limit }, signal), scope, true)
      const seen = new Set<number>()
      const candles = list(result.list, limit)
        .map((value) => {
          const bar = list(value, 7)
          requireWire(bar.length === 7)
          const startMs = clock(bar[0])
          requireWire(!seen.has(startMs))
          seen.add(startMs)
          return {
            startMs,
            open: quantity(bar[1], false),
            high: quantity(bar[2], false),
            low: quantity(bar[3], false),
            close: quantity(bar[4], false),
            volume: quantity(bar[5]),
            turnover: quantity(bar[6]),
          }
        })
        .sort((left, right) => left.startMs - right.startMs)
      return { interval, candles }
    },

    async orderbook(scope: Symbol, limit: number, signal?: AbortSignal) {
      const result = record(await read('/v5/market/orderbook', { ...scope, limit }, signal))
      requireWire(result.s === scope.symbol)
      const levels = (value: unknown) =>
        list(value, limit).map((raw) => {
          const level = list(raw, 2)
          requireWire(level.length === 2)
          return { price: quantity(level[0], false), size: quantity(level[1], false) }
        })
      return { timeMs: clock(result.ts), bids: levels(result.b), asks: levels(result.a) }
    },

    async funding(scope: Symbol, limit: number, signal?: AbortSignal) {
      const result = productResult(await read('/v5/market/funding/history', { ...scope, limit }, signal), scope)
      const history = list(result.list, limit).map((value) => {
        const { row } = product(value, scope)
        return { timeMs: clock(row.fundingRateTimestamp), rate: decimal(row.fundingRate) }
      })
      return { history }
    },

    async instrument(scope: Symbol, signal?: AbortSignal) {
      const result = productResult(await read('/v5/market/instruments-info', scope, signal), scope)
      return instrument(single(result.list), scope)
    },
  }
}
