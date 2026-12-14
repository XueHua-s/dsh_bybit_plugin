/** Actual local/public AI brief structures. Dynamic dictionaries retain their JSON representation. */
import { clientErrorCodes, nativeToolSchema } from '@bybit-quant/quant-api-client'
import { DECISION_SCHEMA } from './ai.js'
import {
  type Shape,
  array,
  boolean,
  category,
  choices,
  dictionary,
  failure,
  integer,
  invalidArguments,
  literal,
  nullable,
  number,
  object,
  symbol,
  text,
  union,
} from './ai-research-schema.js'

export const aiLimitsOutput = object({
  startEquityUsd: number,
  riskPerTradePct: number,
  maxPositionPct: number,
  maxOpenPositions: integer,
  maxDailyLossPct: number,
  maxDrawdownPct: number,
  feeBps: number,
  symbols: array(text),
  watchlist: array(text),
  timeframes: array(text),
})
const optionalNumber = nullable(number)
export const briefSignals = object({ bias: choices(['long', 'short', 'flat']), score: number, notes: array(text) })
const numericFields = (names: string[]): Shape => Object.fromEntries(names.map((name) => [name, number]))
export const signalEvaluation = object({
  signals: object({
    supertrend: nullable(object({ dir: { type: 'number', enum: [-1, 1] }, value: number, distancePct: number })),
    squeeze: nullable(object({ on: boolean, ...numericFields(['momentum', 'bbWidthPct', 'kcWidthPct']) })),
    ichimoku: nullable(
      object({
        state: choices(['above', 'below', 'inside']),
        ...numericFields(['tenkan', 'kijun', 'cloudTop', 'cloudBottom']),
        tkCross: choices(['bull', 'bear']),
      }),
    ),
    donchian: nullable(
      object({ breakout: choices(['up', 'down', 'none']), ...numericFields(['high', 'low', 'posPct']) }),
    ),
    adx: nullable(object({ ...numericFields(['adx', 'plusDi', 'minusDi']), trending: boolean })),
  }),
  score: number,
  bias: choices(['long', 'short', 'flat']),
  notes: array(text),
})
const volatility = object({
  regime: choices(['high', 'low', 'normal', 'unknown']),
  atrPct: optionalNumber,
  ratio: optionalNumber,
})
export const trendFrame = union(
  object({ bars: integer, state: literal('range'), note: text, vol: volatility }),
  object({
    bars: integer,
    state: choices(['up', 'down', 'range']),
    close: number,
    sma20: number,
    sma50: optionalNumber,
    sma200: optionalNumber,
    atrPct: optionalNumber,
    rangePosPct: number,
    high20: number,
    low20: number,
    retPct: object({ bars5: optionalNumber, bars20: optionalNumber, bars60: optionalNumber }),
    vol: volatility,
  }),
)
export const framesOutput = dictionary(trendFrame, '^(?:[0-9]+|D|W|M)$')
export const bookPressureOutput = object({
  bidVolume: number,
  askVolume: number,
  imbalancePct: number,
  spreadBps: optionalNumber,
})
const tupleFeature: Shape = { type: 'array', items: [text, number], minItems: 2, maxItems: 2, additionalItems: false }
export const strategyIdeaOutput = object(
  {
    strategy_id: text,
    name: text,
    version: text,
    source_repository: text,
    source_commit: nullable(text),
    license: text,
    lifecycle_status: text,
    validation_status: text,
    supported_markets: array(text),
    ready: boolean,
    research_target_exposure: optionalNumber,
    reason: text,
    features: array(tupleFeature),
    research_only: literal(true),
    deployment_eligible: literal(false),
  },
  [
    'strategy_id',
    'name',
    'version',
    'source_repository',
    'source_commit',
    'license',
    'lifecycle_status',
    'validation_status',
    'supported_markets',
    'ready',
    'research_target_exposure',
    'reason',
    'features',
  ],
)
const strategyEvidence = union(
  object({ status: literal('unavailable'), code: text }),
  object(
    {
      status: literal('available'),
      symbol,
      market: category,
      interval: text,
      snapshot_status: choices(['fresh', 'stale', 'empty']),
      snapshot_age_ms: nullable(integer),
      newest_timestamp_ms: nullable(integer),
      strategy_count: integer,
      strategies: array(strategyIdeaOutput),
      research_only: literal(true),
      deployment_eligible: literal(false),
    },
    [
      'status',
      'symbol',
      'market',
      'interval',
      'snapshot_status',
      'snapshot_age_ms',
      'newest_timestamp_ms',
      'strategy_count',
      'strategies',
    ],
  ),
)
export const symbolBriefOutput = object(
  {
    symbol,
    category,
    price: number,
    priceObservedAt: integer,
    change24hPct: number,
    high24h: number,
    low24h: number,
    turnover24hUsd: number,
    fundingRatePct: optionalNumber,
    fundingHistoryPct: array(number),
    openInterest: optionalNumber,
    book: bookPressureOutput,
    qtyStep: nullable(text),
    minNotionalUsd: optionalNumber,
    frames: framesOutput,
    primary: object({
      interval: text,
      state: choices(['up', 'down', 'range']),
      atrPct: optionalNumber,
      volRegime: choices(['high', 'low', 'normal', 'unknown']),
      rangePosPct: optionalNumber,
      signals: nullable(briefSignals),
    }),
    signals: nullable(signalEvaluation),
    strategyEvidence,
    roundTripCostBps: number,
  },
  [
    'symbol',
    'category',
    'price',
    'priceObservedAt',
    'change24hPct',
    'high24h',
    'low24h',
    'turnover24hUsd',
    'fundingRatePct',
    'fundingHistoryPct',
    'openInterest',
    'book',
    'qtyStep',
    'minNotionalUsd',
    'frames',
    'primary',
    'signals',
    'roundTripCostBps',
  ],
)
const candidate = object(
  {
    symbol,
    category,
    baseCoin: text,
    quoteCoin: text,
    contractType: text,
    price: number,
    change24hPct: number,
    turnover24h: number,
    spreadBps: number,
    fundingRatePct: number,
    openInterest: number,
    rules: object(
      { qtyStep: text, minimumQuantity: number, minimumNotionalUsd: number, tickSize: text, maxLeverage: number },
      ['qtyStep', 'minimumQuantity', 'tickSize'],
    ),
  },
  ['symbol', 'category', 'baseCoin', 'quoteCoin', 'price', 'change24hPct', 'turnover24h', 'spreadBps', 'rules'],
)
const universe = object({
  category,
  observedAt: integer,
  expiresAt: integer,
  catalogueSize: integer,
  eligibleCount: integer,
  candidates: array(candidate),
})
const advisory = union(
  object({ ok: literal(true), status: literal(200), data: nativeToolSchema('TestnetStrategyPlan') }),
  object(
    { ok: literal(false), code: choices([...clientErrorCodes, 'testnet_observation_disabled']), status: integer },
    ['ok', 'code'],
  ),
)
export const publicAiBriefOutput = object(
  {
    next: text,
    evidenceReadySymbols: array(symbol),
    brief: nullable(
      object({
        at: text,
        category,
        timeframes: array(text),
        symbols: array(symbolBriefOutput),
        limits: aiLimitsOutput,
        instruction: text,
      }),
    ),
    candidateUniverse: universe,
    decisionSchema: object(
      Object.fromEntries(Object.entries(DECISION_SCHEMA).map(([name, value]) => [name, literal(value)])),
    ),
    track: object({
      equityUsd: number,
      openPositions: array(text),
      openPositionSides: dictionary(choices(['long', 'short']), '^[A-Z0-9]{1,32}$'),
      decisions: integer,
    }),
    selectedSymbols: array(symbol),
    testnetStrategySymbols: array(symbol),
    testnetAdvisoryPlan: advisory,
  },
  ['next', 'brief', 'candidateUniverse', 'decisionSchema', 'track', 'selectedSymbols'],
)
export const aiBriefUnavailable = object({
  ok: literal(false),
  code: choices(['candidate_discovery_unavailable', 'paper_fixture_unavailable', 'paper_risk_unavailable']),
  next: text,
})
export const commonAiFailure = union(
  invalidArguments,
  failure(['background_market_evidence_insufficient', 'background_cycle_protected']),
)
