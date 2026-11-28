import type { Engine } from './engine.js'
import type { Candle, Category } from './bybit-types.js'

/** Supply bounded public candle evidence to the engine's research API. */
export function strategyEvidenceReader(engine: Engine, signal?: AbortSignal) {
  return async ({
    symbol,
    category,
    interval,
    bars,
    fundingRate,
  }: {
    symbol: string
    category: Category
    interval: string
    bars: Candle[]
    fundingRate: number | undefined
  }): Promise<Record<string, unknown>> => {
    const result = await engine.strategyEvidence(
      {
        symbol,
        market: category,
        interval,
        bars: bars.map((bar) => ({
          timestamp_ms: bar.t,
          open: bar.o,
          high: bar.h,
          low: bar.l,
          close: bar.c,
          volume: bar.v,
        })),
        ...(category === 'linear' && fundingRate !== undefined ? { funding_rate: fundingRate } : {}),
      },
      signal,
    )
    return result.ok ? { status: 'available', ...result.data } : { status: 'unavailable', code: result.code }
  }
}
