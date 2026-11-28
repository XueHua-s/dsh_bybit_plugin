import type { paths, components } from './generated/testnet-paths.js'
import { createTransport, localBaseUrl, TransportError } from './transport.js'
import type { ClientFailure, ClientOptions, RequestOptions } from './index.js'
import { validateResponse } from './validation.js'
import type { TradingBook } from './paper.js'
import { mutationOutcome } from './mutation-outcome.js'
import type { MutationUncertain } from './mutation-outcome.js'
import { validStrategyRef } from './strategy.js'
import { validRiskClock } from './native-risk.js'
import type { NativeRiskObservation } from './native-risk.js'
import {
  matchesVenueHistory,
  venueHistoryParams,
  type VenueHistoryQuery,
  type VenueHistoryView,
} from './venue-history.js'

export type TestnetStatus = components['schemas']['TestnetStatus']
export type TestnetEntryReceipt = components['schemas']['TestnetEntryReceipt']
export type TestnetEntryAction = TestnetEntryReceipt['action']
export type TestnetEntryResult = TestnetResult<TestnetEntryReceipt> | MutationUncertain<{ action: 'query_status' }>
export type TestnetCommand = components['schemas']['TestnetCommand']
export type TestnetStrategyPlan = components['schemas']['TestnetStrategyPlan']
export type TestnetStrategyHistory = components['schemas']['TestnetStrategyHistory']
export type TestnetStrategyReceipt = components['schemas']['TestnetStrategyReceipt']
export type TestnetStrategyRequest =
  paths['/api/v1/testnet/strategy-requests']['post']['requestBody']['content']['application/json']
export type TestnetResult<T, Status extends 200 | 202 = 200> = { ok: true; status: Status; data: T } | ClientFailure

type TestnetOptions = Pick<ClientOptions, 'fetch' | 'serviceCapability'> & {
  baseUrl: string
  sessionId: string
  proposalCapability?: ClientOptions['serviceCapability']
  controlCapability?: ClientOptions['serviceCapability']
}
const ID = /^[A-Za-z0-9_.:-]{1,128}$/u
const LINEAR_USDT = /^[A-Z0-9]{1,24}USDT$/u

/** Read the configured Testnet owner over the same bounded, origin-fenced transport. */
export function createTestnetReadClient(options: TestnetOptions) {
  const origin = localBaseUrl(options.baseUrl)
  const sessionId = options.sessionId
  const capability = options.serviceCapability
  if (!ID.test(sessionId)) throw new Error('invalid_config')
  const fetcher = options.fetch ?? globalThis.fetch
  const observation = createTransport(fetcher, 2000, 16384)
  const planning = createTransport(fetcher, 5000, 65536)
  const books = createTransport(fetcher, 5000, 192 * 1024)

  type Schema =
    | 'TestnetStatus'
    | 'TestnetCommand'
    | 'TestnetStrategyPlan'
    | 'TestnetStrategyReceipt'
    | 'TestnetStrategyHistory'
    | 'TradingBook'
    | 'TestnetEntryReceipt'
    | 'NativeRiskObservation'
    | 'VenueHistoryView'
  async function request<T extends Schema, S extends 200 | 202>(
    schema: T,
    outgoing: Request,
    expected: S,
    principal: ClientOptions['serviceCapability'],
  ): Promise<TestnetResult<components['schemas'][T], S>> {
    if (!principal) return { ok: false, code: 'capability_unavailable' }
    const transport =
      schema === 'TradingBook'
        ? books
        : schema === 'TestnetStrategyPlan' ||
            schema === 'TestnetStrategyHistory' ||
            schema === 'TestnetEntryReceipt' ||
            schema === 'VenueHistoryView'
          ? planning
          : observation
    try {
      const response = await transport.fetch(outgoing, { origin, capability: principal })
      const value: unknown = await response.json()
      const status = response.status
      if (status !== expected) {
        if (!validateResponse('TestnetReadError', value)) return { ok: false, status, code: 'invalid_response' }
        const code =
          status === 401
            ? 'authentication_required'
            : status === 403
              ? 'forbidden'
              : status === 404
                ? 'not_found'
                : status === 409
                  ? 'conflict'
                  : status === 422
                    ? 'invalid_request'
                    : status === 503
                      ? 'unavailable'
                      : 'http_error'
        return { ok: false, status, code }
      }
      if (!validateResponse(schema, value) || value.session_id !== sessionId || value.environment !== 'testnet') {
        return { ok: false, status, code: 'invalid_response' }
      }
      return { ok: true, status: expected, data: value }
    } catch (error: unknown) {
      return { ok: false, code: error instanceof TransportError ? error.code : 'invalid_response' }
    }
  }
  function read<T extends Schema>(path: keyof paths, schema: T, signal?: AbortSignal, query?: URLSearchParams) {
    const url = new URL(path, origin)
    if (query !== undefined) url.search = query.toString()
    return request(schema, new Request(url, signal ? { signal } : {}), 200, capability)
  }
  return {
    async changeEntry(
      action: TestnetEntryAction,
      requestId: string,
      opts: RequestOptions = {},
    ): Promise<TestnetEntryResult> {
      if (!ID.test(requestId) || (action !== 'freeze' && action !== 'stop'))
        return { ok: false, code: 'invalid_request' }
      const path: keyof paths = '/api/v1/testnet/entry-control'
      const outgoing = new Request(new URL(path, origin), {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ environment: 'testnet', session_id: sessionId, request_id: requestId, action }),
        ...(opts.signal === undefined ? {} : { signal: opts.signal }),
      })
      const result = await request('TestnetEntryReceipt', outgoing, 200, options.controlCapability)
      const recovery = { action: 'query_status' } as const
      if (
        result.ok &&
        (result.data.request_id !== requestId ||
          result.data.action !== action ||
          result.data.entry_revision < result.data.applied_revision ||
          (result.data.entry_revision === result.data.applied_revision && result.data.entry_mode !== action))
      ) {
        return { ok: false, code: 'outcome_uncertain', cause: 'invalid_response', recovery }
      }
      return mutationOutcome(result, recovery)
    },
    book(request: RequestOptions = {}): Promise<TestnetResult<TradingBook>> {
      return read('/api/v1/testnet/book', 'TradingBook', request.signal)
    },
    async risk(options: RequestOptions = {}): Promise<TestnetResult<NativeRiskObservation>> {
      const result = await read('/api/v1/testnet/risk', 'NativeRiskObservation', options.signal)
      return result.ok && !validRiskClock(result.data) ? { ok: false, status: 200, code: 'invalid_response' } : result
    },
    async venueHistory(
      query: VenueHistoryQuery,
      options: RequestOptions = {},
    ): Promise<TestnetResult<VenueHistoryView>> {
      const params = venueHistoryParams(query)
      if (params === null) return { ok: false, code: 'invalid_request' }
      const result = await read('/api/v1/testnet/venue-history', 'VenueHistoryView', options.signal, params)
      return result.ok && !matchesVenueHistory(result.data, query)
        ? { ok: false, status: 200, code: 'invalid_response' }
        : result
    },
    async status(request: RequestOptions = {}): Promise<TestnetResult<TestnetStatus>> {
      const result = await read('/api/v1/testnet/status', 'TestnetStatus', request.signal)
      if (
        result.ok &&
        result.data.scheduling_allowed &&
        !(
          result.data.entry_mode === 'open' &&
          result.data.reconciliation_fresh &&
          result.data.private_stream_healthy &&
          result.data.native_state === 'connected'
        )
      )
        return { ok: false, code: 'invalid_response' }
      return result
    },
    async command(requestId: string, request: RequestOptions = {}): Promise<TestnetResult<TestnetCommand>> {
      if (!ID.test(requestId)) return { ok: false, code: 'invalid_request' }
      const result = await read(
        '/api/v1/testnet/commands/by-request',
        'TestnetCommand',
        request.signal,
        new URLSearchParams({ request_id: requestId }),
      )
      return result.ok && result.data.request_id !== requestId ? { ok: false, code: 'invalid_response' } : result
    },
    async strategyPlan(
      symbols: readonly string[],
      request: RequestOptions = {},
    ): Promise<TestnetResult<TestnetStrategyPlan>> {
      const scope = new Set(symbols)
      if (
        scope.size < 1 ||
        scope.size > 4 ||
        scope.size !== symbols.length ||
        symbols.some((symbol) => !LINEAR_USDT.test(symbol))
      ) {
        return { ok: false, code: 'invalid_request' }
      }
      const result = await read(
        '/api/v1/testnet/strategy-plan',
        'TestnetStrategyPlan',
        request.signal,
        new URLSearchParams(symbols.map((symbol) => ['symbol', symbol])),
      )
      if (result.ok) {
        const choices = new Set(result.data.choices.map((choice) => choice.symbol))
        if (
          choices.size !== scope.size ||
          choices.size !== result.data.choices.length ||
          [...choices].some((symbol) => !scope.has(symbol))
        ) {
          return { ok: false, code: 'invalid_response' }
        }
      }
      return result
    },
    async strategyReceipt(
      requestId: string,
      opts: RequestOptions = {},
    ): Promise<TestnetResult<TestnetStrategyReceipt>> {
      if (!ID.test(requestId)) return { ok: false, code: 'invalid_request' }
      const result = await read(
        '/api/v1/testnet/strategy-requests',
        'TestnetStrategyReceipt',
        opts.signal,
        new URLSearchParams({ request_id: requestId }),
      )
      return result.ok && result.data.request_id !== requestId ? { ok: false, code: 'invalid_response' } : result
    },
    async strategyHistory(options: RequestOptions = {}): Promise<TestnetResult<TestnetStrategyHistory>> {
      const result = await read('/api/v1/testnet/strategy-history', 'TestnetStrategyHistory', options.signal)
      return result.ok && !historyMatches(result.data, sessionId) ? { ok: false, code: 'invalid_response' } : result
    },
    async submitStrategy(
      input: TestnetStrategyRequest,
      opts: RequestOptions = {},
    ): Promise<TestnetResult<TestnetStrategyReceipt, 202>> {
      const url = new URL('/api/v1/testnet/strategy-requests', origin)
      const outgoing = new Request(url, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(input),
        ...(opts.signal === undefined ? {} : { signal: opts.signal }),
      })
      const result = await request('TestnetStrategyReceipt', outgoing, 202, options.proposalCapability)
      return result.ok && result.data.request_id !== input.request_id ? { ok: false, code: 'invalid_response' } : result
    },
    close() {
      observation.close()
      planning.close()
      books.close()
    },
  }
}

function historyMatches(data: TestnetStrategyHistory, sessionId: string): boolean {
  const sameTargets = (plan: components['schemas']['ObservedStrategyPlan']) =>
    new Set(plan.targets.map((target) => target.symbol)).size === plan.targets.length &&
    plan.targets.every((target) => target.strategy === null || validStrategyRef(target.strategy))
  return (
    (data.strategy_grant_active || data.authorized.length === 0) &&
    data.authorized.every(validStrategyRef) &&
    new Set(data.transitions.map((item) => item.receipt.request_id)).size === data.transitions.length &&
    data.transitions.every(
      ({ generation, entry_revision, receipt, initial, reversal }) =>
        generation <= data.generation &&
        entry_revision <= data.entry_revision &&
        receipt.session_id === sessionId &&
        sameTargets(initial) &&
        (reversal === null ||
          (sameTargets(reversal) &&
            reversal.as_of_ms >= initial.as_of_ms &&
            reversal.targets.length === 1 &&
            initial.targets.some((target) => target.symbol === reversal.targets[0]?.symbol))),
    )
  )
}
