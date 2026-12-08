import { createQuantApiClient } from '@bybit-quant/quant-api-client'
import type { InstrumentCategory, StrategyEvidenceRequest } from '@bybit-quant/quant-api-client'
import { createLocalCapabilityProvider, localCapabilityScope } from './local-capability.js'

function capabilityUnavailable(): never {
  throw new Error('capability_unavailable')
}

/** Owns the read-only engine boundary; never receives account credentials or starts a process. */
export function createEngine(config: Record<string, unknown>) {
  if (config.engineBaseUrl !== undefined && typeof config.engineBaseUrl !== 'string') {
    throw new Error('engineBaseUrl must be a numeric loopback HTTP URL')
  }
  const baseUrl = config.engineBaseUrl ?? 'http://127.0.0.1:8765'
  const provider =
    config.engineCapabilitySocket === undefined
      ? undefined
      : createLocalCapabilityProvider(
          localCapabilityScope(config.engineCapabilitySocket, baseUrl, 'market-observation', 'market'),
        )
  const options = { baseUrl, maxResponseBytes: 262144, engineCapability: provider?.resolve ?? capabilityUnavailable }
  const client = createQuantApiClient({ ...options, timeoutMs: 2000 })
  const research = createQuantApiClient({ ...options, timeoutMs: 16000 })
  const environmentMatches = config.env === undefined || config.env === 'testnet'
  const context = { source: 'quant-engine', environment: 'testnet', category: 'linear', executionReady: false } as const
  const mismatch = { ok: false, code: 'environment_mismatch' } as const
  return {
    strategies: research.strategies,
    researchLab: research.researchLab,
    /** Readiness describes public ingestion only, never account/execution readiness. */
    async status(signal?: AbortSignal) {
      const result = environmentMatches ? await client.health(signal === undefined ? {} : { signal }) : mismatch
      return { ...context, ...result }
    },
    /** Preserve partial/null ticker facts; never fill gaps with REST or chart data. */
    async market(symbol: string, signal?: AbortSignal) {
      const result = environmentMatches ? await client.market(symbol, signal === undefined ? {} : { signal }) : mismatch
      return { ...context, ...result }
    },
    async instrumentMetadata(symbol: string, category: InstrumentCategory, signal?: AbortSignal) {
      const result = environmentMatches
        ? await research.instrumentMetadata(symbol, category, signal === undefined ? {} : { signal })
        : mismatch
      return { ...context, category, ...result }
    },
    async orderBook(symbol: string, signal?: AbortSignal) {
      const result = environmentMatches
        ? await client.orderBook(symbol, signal === undefined ? {} : { signal })
        : mismatch
      return { ...context, ...result }
    },
    async liquidations(symbol: string, signal?: AbortSignal) {
      const result = environmentMatches
        ? await client.liquidations(symbol, signal === undefined ? {} : { signal })
        : mismatch
      return { ...context, ...result }
    },
    async trades(symbol: string, signal?: AbortSignal) {
      const result = environmentMatches ? await client.trades(symbol, signal === undefined ? {} : { signal }) : mismatch
      return { ...context, ...result }
    },
    async venueEvidence(symbol: string, signal?: AbortSignal) {
      const result = environmentMatches
        ? await client.venueEvidence(symbol, signal === undefined ? {} : { signal })
        : mismatch
      return { ...context, ...result }
    },
    /** Submit only caller-fetched OHLCV to the bounded research endpoint. */
    async strategyEvidence(request: StrategyEvidenceRequest, signal?: AbortSignal) {
      const result = environmentMatches
        ? await client.strategyEvidence(request, signal === undefined ? {} : { signal })
        : mismatch
      return { ...context, ...result }
    },
    close() {
      client.close()
      research.close()
      provider?.close()
    },
  }
}

export type Engine = ReturnType<typeof createEngine>
