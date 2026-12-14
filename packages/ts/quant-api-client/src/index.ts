import { createLabApi } from './research-lab.js'
import type { ResearchLabApi } from './research-lab.js'
import { researchRequest, signalOptions } from './research-contract.js'
export { researchReportKinds } from './research-lab.js'
export { researchSchema, tradingSchema, validLabRequest } from './research-contract.js'
export { nativeToolSchema, clientErrorCodes } from './native-tool-schema.js'
export type { ResearchLabApi, ResearchReportKind, ScheduledResearchReview } from './research-lab.js'
import { createPaperApi } from './paper.js'
import type { PaperApi } from './paper.js'
export type {
  PaperApi,
  PaperStatus,
  PaperSessionRequest,
  PaperSubmitRequest,
  PaperCommand,
  PaperFixtureSnapshot,
  PaperAiCycleRequest,
  PaperAiCycleReceipt,
  PaperResult,
  PaperFailure,
  PaperUncertain,
} from './paper.js'
export type { PaperRiskObservation, TradingBook } from './paper.js'
import { createStrategyApi } from './strategy.js'
import type { StrategyApi } from './strategy.js'
export { strategyResponseShape, validStrategyDataset, validStrategyRef } from './strategy.js'
export type {
  StrategyApi,
  StrategyBacktestRequest,
  StrategyBacktestReceipt,
  StrategyCatalog,
  StrategyDetail,
  StrategyRef,
  StrategyStudy,
} from './strategy.js'
import createClient from 'openapi-fetch'
import type { paths, components } from './generated/paths.js'
export { createTestnetReadClient, testnetSelectionShape } from './testnet.js'
export { createDemoReadClient } from './demo.js'
export { createDemoControlClient } from './demo-control.js'
export type { DemoEntryAction, DemoEntryReceipt, DemoEntryResult } from './demo-control.js'
export { createDshApiClient, validateDshApiValue } from './dsh.js'
export type {
  DshAgentStatus,
  DshConnectAction,
  DshDecisionQuery,
  DshDecisionResponse,
  DshOAuthAttempt,
  DshOAuthStatus,
  DshPaths,
} from './dsh.js'
export { createTradingReadClient } from './trading-read.js'
export type {
  TradingAccount,
  TradingEvent,
  TradingEventPage,
  TradingOrders,
  TradingPositions,
  TradingReadScope,
  TradingReadStatus,
} from './trading-read.js'
export type { TradingStreamEvent } from './trading-event-stream.js'
export type { DemoCommand, DemoOwnerStatus, DemoTradingBook, DemoObservation } from './demo.js'
export { createMainnetReadClient } from './mainnet.js'
export type { MainnetObservation, MainnetOwnerStatus, MainnetTradingBook } from './mainnet.js'
export type { NativeRiskObservation } from './native-risk.js'
export { parseVenueHistoryQuery, venueHistoryParams, VENUE_HISTORY_DAY_MS } from './venue-history.js'
export type { VenueHistoryQuery, VenueHistoryView } from './venue-history.js'
export { createMainnetControlClient } from './mainnet-control.js'
export type {
  MainnetApprovalPreview,
  MainnetControlResult,
  MainnetEmergencyStopped,
  MainnetGranted,
  MainnetPositionExitApproved,
  MainnetPositionExitPreview,
  MainnetStopped,
  MainnetStrategyPlan,
  MainnetStrategyReceipt,
  MainnetStrategyRequest,
} from './mainnet-control.js'
export type { TestnetEntryAction, TestnetEntryReceipt, TestnetEntryResult } from './testnet.js'
export { TESTNET_PERFORMANCE_DAY_MS, testnetPerformanceParams } from './testnet-performance.js'
export type { TestnetPerformanceQuery, TestnetStrategyPerformance } from './testnet-performance.js'
export type {
  TestnetStatus,
  TestnetActivationRequest,
  TestnetActivationReceipt,
  TestnetActivationResult,
  TestnetActivationSet,
  TestnetCommand,
  TestnetResult,
  TestnetStrategyHistory,
  TestnetStrategyExecutionEvidence,
  TestnetStrategyPlan,
  TestnetStrategyReceipt,
  TestnetStrategyRequest,
} from './testnet.js'
import { boundedInteger, createTransport, localBaseUrl, TransportError } from './transport.js'
import type { ClientErrorCode } from './transport.js'
import { validateResponse } from './validation.js'

export type HealthResponse = components['schemas']['HealthResponse']
export type MarketResponse = components['schemas']['MarketResponse']
export type InstrumentCategory = components['schemas']['InstrumentCategory']
export type InstrumentMetadataResponse = components['schemas']['InstrumentMetadataResponse']
export type InstrumentCatalogPage = components['schemas']['InstrumentCatalogPage']
export type InstrumentCatalogQuery = paths['/api/v1/instruments']['get']['parameters']['query']
export type OrderBookResponse = components['schemas']['OrderBookResponse']
export type LiquidationsResponse = components['schemas']['LiquidationsResponse']
export type RecentTradesResponse = components['schemas']['RecentTradesResponse']
export type StrategyEvidenceRequest = components['schemas']['StrategyEvidenceRequest']
export type StrategyEvidenceResponse = components['schemas']['StrategyEvidenceResponse']
export type StrategyCandidateList = components['schemas']['StrategyCandidateList']
export type { paths, components, ClientErrorCode }
export interface RequestOptions {
  signal?: AbortSignal
}
export interface ClientOptions {
  baseUrl?: string
  timeoutMs?: number
  maxResponseBytes?: number
  /** Injectable transport for deterministic tests; production defaults to global fetch. */
  fetch?: typeof globalThis.fetch
  /** Trusted Host injection, resolved outside model tools. Never ordinary configuration or DTO data. */
  serviceCapability?: () => string | Promise<string>
  proposalCapability?: () => string | Promise<string>
  /** Process-private capability for the independent market and research service. */
  engineCapability?: () => string | Promise<string>
}
export interface ClientFailure {
  ok: false
  code: ClientErrorCode
  status?: number
}
export type HealthResult = { ok: true; status: 200 | 503; data: HealthResponse } | ClientFailure
export type MarketResult = { ok: true; status: 200; data: MarketResponse } | ClientFailure
export type InstrumentMetadataResult = { ok: true; status: 200; data: InstrumentMetadataResponse } | ClientFailure
export type InstrumentCatalogResult = { ok: true; status: 200; data: InstrumentCatalogPage } | ClientFailure
export type OrderBookResult = { ok: true; status: 200; data: OrderBookResponse } | ClientFailure
export type LiquidationsResult = { ok: true; status: 200; data: LiquidationsResponse } | ClientFailure
export type RecentTradesResult = { ok: true; status: 200; data: RecentTradesResponse } | ClientFailure
export type VenueEvidenceResult =
  | { ok: true; status: 200; data: components['schemas']['VenueEvidenceResponse'] }
  | ClientFailure
export type StrategyEvidenceResult = { ok: true; status: 200; data: StrategyEvidenceResponse } | ClientFailure
export interface QuantApiClient {
  readonly paper: PaperApi
  readonly strategies: StrategyApi
  readonly researchLab: ResearchLabApi
  health(options?: RequestOptions): Promise<HealthResult>
  market(symbol: string, options?: RequestOptions): Promise<MarketResult>
  instrumentMetadata(
    symbol: string,
    category: InstrumentCategory,
    options?: RequestOptions,
  ): Promise<InstrumentMetadataResult>
  instruments(query: InstrumentCatalogQuery, options?: RequestOptions): Promise<InstrumentCatalogResult>
  orderBook(symbol: string, options?: RequestOptions): Promise<OrderBookResult>
  liquidations(symbol: string, options?: RequestOptions): Promise<LiquidationsResult>
  trades(symbol: string, options?: RequestOptions): Promise<RecentTradesResult>
  venueEvidence(symbol: string, options?: RequestOptions): Promise<VenueEvidenceResult>
  strategyEvidence(request: StrategyEvidenceRequest, options?: RequestOptions): Promise<StrategyEvidenceResult>
  close(): void
}

function failure(error: unknown): ClientFailure {
  return { ok: false, code: error instanceof TransportError ? error.code : 'invalid_response' }
}
function httpFailure(status: number): ClientFailure {
  return { ok: false, status, code: status === 404 ? 'not_found' : status === 503 ? 'unavailable' : 'http_error' }
}

const evidenceIntervals = new Set(['1', '3', '5', '15', '30', '60', '120', '240', '360', '720', 'D', 'W', 'M'])

function validEvidenceRequest(request: StrategyEvidenceRequest): boolean {
  if (
    !/^[A-Z0-9]{2,32}$/u.test(request.symbol) ||
    (request.market !== 'spot' && request.market !== 'linear') ||
    !evidenceIntervals.has(request.interval) ||
    request.bars.length > 1000 ||
    (request.funding_rate !== undefined &&
      request.funding_rate !== null &&
      (request.market !== 'linear' || !Number.isFinite(request.funding_rate) || Math.abs(request.funding_rate) > 0.1))
  )
    return false
  let previousTimestamp = -1
  for (const bar of request.bars) {
    if (
      !Number.isSafeInteger(bar.timestamp_ms) ||
      bar.timestamp_ms < 0 ||
      bar.timestamp_ms <= previousTimestamp ||
      [bar.open, bar.high, bar.low, bar.close, bar.volume].some((value) => !Number.isFinite(value)) ||
      Math.min(bar.open, bar.high, bar.low, bar.close) <= 0 ||
      bar.volume < 0 ||
      bar.high < Math.max(bar.open, bar.close) ||
      bar.low > Math.min(bar.open, bar.close)
    )
      return false
    previousTimestamp = bar.timestamp_ms
  }
  return true
}

/** Read-only loopback engine access. Invalid configuration throws a fixed-code error.
 * Wire DTOs are generated; requests return safe outcomes and never provider exception text.
 */
export function createQuantApiClient(options: ClientOptions = {}): QuantApiClient {
  const baseUrl = localBaseUrl(options.baseUrl ?? 'http://127.0.0.1:8765')
  const transport = createTransport(
    options.fetch ?? globalThis.fetch,
    boundedInteger(options.timeoutMs ?? 3000, 1, 60000),
    boundedInteger(options.maxResponseBytes ?? 65536, 256, 1048576),
  )
  const authority = options.engineCapability && { origin: baseUrl, capability: options.engineCapability }
  const client = createClient<paths>({
    baseUrl,
    fetch: (request) => transport.fetch(request, authority),
    redirect: 'manual',
  })
  async function marketStream<
    Schema extends 'OrderBookResponse' | 'LiquidationsResponse' | 'RecentTradesResponse' | 'VenueEvidenceResponse',
  >(
    path:
      | '/api/v1/market/{symbol}/orderbook'
      | '/api/v1/market/{symbol}/liquidations'
      | '/api/v1/market/{symbol}/trades'
      | '/api/v1/market/{symbol}/venue-evidence',
    schema: Schema,
    symbol: string,
    options: RequestOptions,
  ): Promise<{ ok: true; status: 200; data: components['schemas'][Schema] } | ClientFailure> {
    if (!/^[A-Z0-9]{2,32}$/u.test(symbol)) return { ok: false, code: 'invalid_symbol' }
    try {
      const result = await client.GET(path, {
        params: { path: { symbol } },
        ...(options.signal ? { signal: options.signal } : {}),
      })
      const status = result.response.status
      if (status !== 200) return httpFailure(status)
      const value: unknown = result.data
      if (!validateResponse(schema, value) || value.symbol !== symbol)
        return { ok: false, code: 'invalid_response', status }
      return { ok: true, status: 200, data: value }
    } catch (error: unknown) {
      return failure(error)
    }
  }
  return {
    close: transport.close,
    strategies: createStrategyApi(client),
    researchLab: createLabApi(client),
    paper: createPaperApi(baseUrl, transport, options.serviceCapability),
    instruments({ category, limit = 50, cursor }, options = {}) {
      const pattern = /^[0-9a-f]{64}\.[A-Z0-9]{2,32}$/u
      if (
        (category !== 'spot' && category !== 'linear') ||
        !Number.isSafeInteger(limit) ||
        limit < 1 ||
        limit > 100 ||
        (cursor != null && !pattern.test(cursor))
      )
        return Promise.resolve({ ok: false, code: 'invalid_request' })
      return researchRequest(
        'InstrumentCatalogPage',
        () =>
          client.GET('/api/v1/instruments', {
            params: { query: { category, limit, ...(cursor == null ? {} : { cursor }) } },
            ...signalOptions(options),
          }),
        (data) =>
          data.environment === 'testnet' &&
          data.source === 'bybit_v5_public_instruments' &&
          data.execution_ready === false &&
          data.category === category &&
          data.instruments.length <= limit &&
          data.instruments.every(
            (row, index) =>
              row.symbol === row.base_asset + row.quote_asset &&
              (category !== 'linear' || row.quote_asset === 'USDT') &&
              row.symbol > (data.instruments[index - 1]?.symbol ?? cursor?.slice(65) ?? ''),
          ) &&
          (data.next_cursor === null ||
            (data.instruments.length === limit &&
              data.next_cursor.slice(65) === data.instruments.at(-1)?.symbol &&
              (cursor == null || data.next_cursor.slice(0, 65) === cursor.slice(0, 65)))),
      )
    },
    instrumentMetadata(symbol, category, options = {}) {
      if (!/^[A-Z0-9]{2,32}$/u.test(symbol)) return Promise.resolve({ ok: false, code: 'invalid_symbol' })
      if (category !== 'linear' && category !== 'spot') return Promise.resolve({ ok: false, code: 'invalid_request' })
      return researchRequest(
        'InstrumentMetadataResponse',
        () =>
          client.GET('/api/v1/market/{symbol}/instrument', {
            params: { path: { symbol }, query: { category } },
            ...signalOptions(options),
          }),
        (data) =>
          data.environment === 'testnet' &&
          data.execution_ready === false &&
          data.source === 'bybit_v5_public_instruments' &&
          data.first_observed_ms <= data.observed_at_ms &&
          data.instrument.symbol === symbol &&
          data.instrument.category === category &&
          symbol === data.instrument.base_asset + data.instrument.quote_asset &&
          (category === 'spot'
            ? data.instrument.quote_step !== null &&
              data.instrument.minimum_quantity === null &&
              data.instrument.funding_interval_minutes === null
            : data.instrument.quote_asset === 'USDT' &&
              data.instrument.quote_step === null &&
              data.instrument.minimum_quantity !== null &&
              data.instrument.funding_interval_minutes !== null),
      )
    },
    async health(requestOptions = {}) {
      try {
        const result = await client.GET(
          '/api/v1/health',
          requestOptions.signal ? { signal: requestOptions.signal } : {},
        )
        const status = result.response.status
        if (status !== 200 && status !== 503) return httpFailure(status)
        const value: unknown = status === 200 ? result.data : result.error
        if (!validateResponse('HealthResponse', value)) return { ok: false, code: 'invalid_response', status }
        if (
          (status === 200 && (!value.ready || value.status !== 'ready')) ||
          (status === 503 && (value.ready || value.status === 'ready'))
        )
          return { ok: false, code: 'invalid_response', status }
        // Never surface arbitrary local provider diagnostics to DSH/model callers.
        return { ok: true, status, data: { ...value, last_error: value.last_error === null ? null : 'engine_error' } }
      } catch (error: unknown) {
        return failure(error)
      }
    },
    async market(symbol, requestOptions = {}) {
      if (!/^[A-Z0-9]{1,32}$/u.test(symbol)) return { ok: false, code: 'invalid_symbol' }
      try {
        const result = await client.GET('/api/v1/market/{symbol}', {
          params: { path: { symbol } },
          ...(requestOptions.signal ? { signal: requestOptions.signal } : {}),
        })
        const status = result.response.status
        if (status !== 200) return httpFailure(status)
        const value: unknown = result.data
        if (
          !validateResponse('MarketResponse', value) ||
          value.symbol !== symbol ||
          value.age_seconds < 0 ||
          value.event_time_ms < 0 ||
          [value.last_price, value.bid_price, value.ask_price].some((price) => price !== null && price <= 0)
        )
          return { ok: false, code: 'invalid_response', status }
        return { ok: true, status: 200, data: value }
      } catch (error: unknown) {
        return failure(error)
      }
    },
    orderBook(symbol, options = {}) {
      return marketStream('/api/v1/market/{symbol}/orderbook', 'OrderBookResponse', symbol, options)
    },
    liquidations(symbol, options = {}) {
      return marketStream('/api/v1/market/{symbol}/liquidations', 'LiquidationsResponse', symbol, options)
    },
    async trades(symbol, options = {}) {
      const result = await marketStream('/api/v1/market/{symbol}/trades', 'RecentTradesResponse', symbol, options)
      if (result.ok) {
        const { trades } = result.data
        if (
          new Set(trades.map((trade) => trade.trade_id)).size !== trades.length ||
          trades.some((trade, i) => i > 0 && trade.event_time_ms > trades[i - 1]!.event_time_ms)
        )
          return { ok: false, code: 'invalid_response', status: 200 }
      }
      return result
    },
    async venueEvidence(symbol, options = {}) {
      const result = await marketStream(
        '/api/v1/market/{symbol}/venue-evidence',
        'VenueEvidenceResponse',
        symbol,
        options,
      )
      if (result.ok) {
        const { inputs, strategies, research_only, deployment_eligible } = result.data
        if (
          research_only !== true ||
          deployment_eligible !== false ||
          (inputs.trades?.length ?? 0) > 60 ||
          strategies.length !== 5 ||
          new Set(strategies.map((row) => row.strategy_id)).size !== strategies.length ||
          strategies.some(
            (row) =>
              row.research_only !== true ||
              row.deployment_eligible !== false ||
              row.ready !== (row.research_target_exposure !== null),
          )
        )
          return { ok: false, code: 'invalid_response', status: 200 }
      }
      return result
    },
    async strategyEvidence(request, requestOptions = {}) {
      if (!validEvidenceRequest(request)) return { ok: false, code: 'invalid_request' }
      try {
        const result = await client.POST('/api/v1/research/strategy-evidence', {
          body: request,
          ...(requestOptions.signal ? { signal: requestOptions.signal } : {}),
        })
        const status = result.response.status
        if (status !== 200) return httpFailure(status)
        const value: unknown = result.data
        const newestTimestamp = request.bars.at(-1)?.timestamp_ms ?? null
        if (
          !validateResponse('StrategyEvidenceResponse', value) ||
          value.symbol !== request.symbol ||
          value.market !== request.market ||
          value.interval !== request.interval ||
          value.research_only !== true ||
          value.deployment_eligible !== false ||
          value.strategy_count !== value.strategies.length ||
          value.newest_timestamp_ms !== newestTimestamp ||
          (request.bars.length === 0 && value.snapshot_status !== 'empty') ||
          (request.bars.length > 0 && value.snapshot_status === 'empty') ||
          value.strategies.some(
            (strategy) =>
              strategy.research_only !== true ||
              strategy.deployment_eligible !== false ||
              strategy.ready !== (strategy.research_target_exposure !== null),
          )
        ) {
          return { ok: false, code: 'invalid_response', status }
        }
        return { ok: true, status: 200, data: value }
      } catch (error: unknown) {
        return failure(error)
      }
    },
  }
}
