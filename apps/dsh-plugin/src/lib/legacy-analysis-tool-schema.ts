/** Existing local backtest, paper, watchlist and signal result contracts. */
import { enumString, object } from './bybit-read-schema.js'
import { legacyInvalidArguments, legacyWindow } from './legacy-market-tool-schema.js'

const string = { type: 'string' }
const number = { type: 'number' }
const integer = { type: 'integer' }
const boolean = { type: 'boolean' }
const category = enumString(['linear', 'spot'])
const array = (items: Record<string, unknown>) => ({ type: 'array', items })
const nullable = (value: Record<string, unknown>) => ({ oneOf: [value, { type: 'null' }] })

/** Shared observation of dynamic discovery, without granting execution authority. */
export const legacyCandidateUniverse = object({
  category,
  observedAt: integer,
  expiresAt: integer,
  catalogueSize: integer,
  eligibleCount: integer,
  candidates: array(
    object(
      {
        symbol: string,
        category,
        baseCoin: string,
        quoteCoin: string,
        contractType: string,
        price: number,
        change24hPct: number,
        turnover24h: number,
        spreadBps: number,
        fundingRatePct: number,
        openInterest: number,
        rules: object(
          {
            qtyStep: string,
            minimumQuantity: number,
            minimumNotionalUsd: number,
            tickSize: string,
            maxLeverage: number,
          },
          ['qtyStep', 'minimumQuantity', 'tickSize'],
        ),
      },
      ['symbol', 'category', 'baseCoin', 'quoteCoin', 'price', 'change24hPct', 'turnover24h', 'spreadBps', 'rules'],
    ),
  ),
})
const paperBook = object({
  currency: string,
  balanceUsd: number,
  positionsValueUsd: number,
  equityUsd: number,
  startingBalanceUsd: number,
  totalReturnPct: number,
  realizedPnlUsd: number,
  unrealizedPnlUsd: number,
  feesPaidUsd: number,
  positions: array(
    object({
      key: string,
      category: string,
      symbol: string,
      qty: number,
      avgPrice: number,
      markPrice: number,
      staleMark: boolean,
      valueUsd: number,
      unrealizedPnlUsd: number,
      unrealizedPnlPct: number,
    }),
  ),
  recentTrades: array(
    object(
      {
        time: integer,
        side: enumString(['buy', 'sell']),
        category: string,
        symbol: string,
        qty: number,
        price: number,
        feeUsd: number,
        realizedPnlUsd: number,
        note: string,
      },
      ['time', 'side', 'category', 'symbol', 'qty', 'price', 'feeUsd'],
    ),
  ),
})
const metrics = object({
  bars: integer,
  finalEquity: number,
  totalReturnPct: number,
  buyHoldReturnPct: number,
  maxDrawdownPct: number,
  trades: integer,
  winRatePct: number,
  avgTradePct: number,
  bestTradePct: number,
  worstTradePct: number,
  profitFactor: nullable(number),
  exposurePct: number,
  feeDragPct: number,
  sharpe: number,
  from: string,
  to: string,
})
const details = {
  ma_cross: object({ fast: integer, slow: integer, fastSma: nullable(number), slowSma: nullable(number) }),
  rsi_reversion: object({ period: integer, entry: number, exit: number, rsi: nullable(number) }),
  breakout: object({ lookback: integer, priorHigh: nullable(number), priorLow: nullable(number) }),
}
const backtest = (strategy: keyof typeof details) =>
  object({
    strategy: enumString([strategy]),
    summary: string,
    symbol: string,
    category,
    interval: string,
    feeBps: number,
    slippageBps: number,
    dataWindow: legacyWindow,
    metrics,
    openPosition: nullable(object({ since: integer, bars: integer })),
    recentTrades: array(
      object({
        entryTime: integer,
        exitTime: integer,
        entryPrice: number,
        exitPrice: number,
        bars: integer,
        pnlPct: number,
      }),
    ),
    signal: object({ time: string, target: enumString(['long', 'flat']), close: number, detail: details[strategy] }),
    note: string,
  })
const filled = { symbol: string, category, qty: number, price: number, feeUsd: number }
const symbols = array(string)
const frame = {
  oneOf: [
    object({ interval: string, error: string }),
    object({
      interval: string,
      bias: enumString(['long', 'short', 'flat']),
      score: number,
      notes: array(string),
      supertrend: nullable(object({ dir: { type: 'integer', enum: [-1, 1] }, value: number, distancePct: number })),
      squeeze: nullable(object({ on: boolean, momentum: number, bbWidthPct: number, kcWidthPct: number })),
      ichimoku: nullable(
        object({ state: enumString(['above', 'below', 'inside']), tkCross: enumString(['bull', 'bear']) }),
      ),
      donchian: nullable(
        object({ breakout: enumString(['up', 'down', 'none']), high: number, low: number, posPct: number }),
      ),
      adx: nullable(object({ adx: number, plusDi: number, minusDi: number, trending: boolean })),
    }),
  ],
}

export const legacyAnalysisOutput = {
  backtest: { oneOf: [legacyInvalidArguments, backtest('ma_cross'), backtest('rsi_reversion'), backtest('breakout')] },
  paper: {
    oneOf: [
      legacyInvalidArguments,
      object({ action: enumString(['status']), env: enumString(['demo', 'live', 'testnet']), book: paperBook }),
      object({ action: enumString(['reset']), book: paperBook, note: string }),
      object({ action: enumString(['buy']), filled: object({ ...filled, notionalUsd: number }), book: paperBook }),
      object({
        action: enumString(['sell']),
        filled: object({ ...filled, proceedsUsd: number, realizedPnlUsd: number }),
        book: paperBook,
      }),
    ],
  },
  watchlist: {
    oneOf: [
      legacyInvalidArguments,
      object({
        action: enumString(['list']),
        symbols,
        source: enumString(['user allow-list', 'plugin config allow-list', 'dynamic discovery']),
        candidateUniverse: legacyCandidateUniverse,
        note: string,
      }),
      object({ action: enumString(['set']), symbols, verified: symbols }),
      object({ action: enumString(['add']), symbols, verified: string }),
      object({ action: enumString(['add']), symbols, note: string }),
      object({ action: enumString(['remove']), symbols, removed: string, note: string }, [
        'action',
        'symbols',
        'removed',
      ]),
    ],
  },
  signals: {
    oneOf: [
      legacyInvalidArguments,
      object({
        sources: object({ supertrend: string, squeeze: string, ichimoku: string, donchian: string, adx: string }),
        timeframes: array(string),
        symbols: array(object({ symbol: string, category, frames: array(frame), consensus: nullable(number) })),
        candidateUniverse: legacyCandidateUniverse,
        note: string,
      }),
    ],
  },
}
