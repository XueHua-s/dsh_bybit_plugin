import type { HostRuntime } from './host-runtime.js'
import { analysisIntervals, researchMarketSnapshot } from './lib/market-research-snapshot.js'
import { enumString, object } from './lib/bybit-read-schema.js'
import { InvalidBybitReadResponse } from './lib/bybit-read-wire.js'

const categories = ['linear', 'spot'] as const
const symbolPattern = /^[A-Z0-9]{2,32}$/
const numeric = { oneOf: [{ type: 'number' }, { type: 'null' }] }
const millis = { oneOf: [{ type: 'integer' }, { type: 'null' }] }
const liquidity = enumString(['normal', 'abnormal', 'empty', 'stale', 'invalid', 'unavailable'])
const regime = object({
  trend: enumString(['bull', 'bear', 'range', 'unknown']),
  volatility: enumString(['high', 'normal', 'low', 'unknown']),
  breakout: enumString(['up', 'down', 'none', 'unknown']),
  liquidity,
  pressure: enumString(['elevated', 'normal', 'unknown']),
  adx: numeric,
  plusDi: numeric,
  minusDi: numeric,
  atrPct: numeric,
  atrRatio: numeric,
  latestReturnPct: numeric,
})
const result = {
  ok: { type: 'boolean', const: true },
  symbol: { type: 'string' },
  category: enumString(categories),
  interval: enumString(analysisIntervals),
  dataEnvironment: enumString(['testnet', 'live']),
  asOfMs: { type: 'integer' },
  status: enumString(['ready', 'stale', 'gapped', 'insufficient_history', 'invalid_bars']),
  researchOnly: { type: 'boolean', const: true },
  executionReady: { type: 'boolean', const: false },
  regime,
}
const details = {
  window: object({ count: { type: 'integer' }, firstStartMs: millis, lastCloseMs: millis }),
  orderBook: object({
    status: liquidity,
    timeMs: millis,
    spreadBps: numeric,
    imbalancePct: numeric,
    bidSize: numeric,
    askSize: numeric,
  }),
  close: { oneOf: [{ type: 'string' }, { type: 'null' }] },
}
const invalidArguments = { ok: false, code: 'invalid_arguments' } as const
const error = object({
  ok: { type: 'boolean', const: false },
  code: enumString(['invalid_arguments', 'cancelled', 'market_data_unavailable', 'invalid_exchange_response']),
})
const parameters = object(
  {
    symbol: { type: 'string', pattern: symbolPattern.source },
    category: enumString(categories),
    interval: enumString(analysisIntervals),
  },
  ['symbol'],
)

export function registerMarketAnalysisTools({ ctx, tool, client, settings, researchMarket }: HostRuntime): void {
  const dataEnvironment = client.env === 'testnet' ? 'testnet' : 'live'
  const market = (dataEnvironment === 'testnet' ? researchMarket.client : client).marketReads

  function register(name: string, description: string, includeDetails: boolean): void {
    ctx.tools.register(
      tool({
        name,
        description,
        parameters,
        concurrent: true,
        outputSchema: { oneOf: [object(includeDetails ? { ...result, ...details } : result), error] },
        async run(args, { signal }) {
          if (!Object.keys(args).every((key) => Object.hasOwn(parameters.properties, key))) return invalidArguments
          if (typeof args.symbol !== 'string' || !symbolPattern.test(args.symbol)) return invalidArguments
          const category = categories.find(
            (item) => item === (args.category === undefined ? settings.defaultCategory : args.category),
          )
          const interval = analysisIntervals.find(
            (item) => item === (args.interval === undefined ? '60' : args.interval),
          )
          if (category === undefined || interval === undefined) return invalidArguments
          if (signal?.aborted === true) return { ok: false, code: 'cancelled' }
          const scope = { symbol: args.symbol, category }
          try {
            const snapshot = await researchMarketSnapshot(market, scope, interval, signal)
            return {
              ok: true,
              ...scope,
              interval,
              dataEnvironment,
              researchOnly: true,
              executionReady: false,
              status: snapshot.status,
              asOfMs: snapshot.asOfMs,
              regime: snapshot.regime,
              ...(includeDetails
                ? { window: snapshot.window, orderBook: snapshot.orderBook, close: snapshot.close }
                : {}),
            }
          } catch (cause) {
            if (aborted(signal)) return { ok: false, code: 'cancelled' }
            if (cause instanceof InvalidBybitReadResponse) return { ok: false, code: 'invalid_exchange_response' }
            return { ok: false, code: 'market_data_unavailable' }
          }
        },
      }),
    )
  }

  register(
    'quant_analyze_market',
    'Observe one Bybit symbol using closed candles and a public order book. Returns timestamped indicators and evidence quality.',
    true,
  )
  register(
    'quant_detect_market_regime',
    'Classify Bybit trend, volatility, breakout, liquidity and market stress for one symbol. Research only.',
    false,
  )
}

function aborted(signal?: AbortSignal): boolean {
  return signal?.aborted === true
}
