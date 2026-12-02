import type { components, paths } from './generated/demo-paths.js'
import type { ClientFailure, ClientOptions, RequestOptions } from './index.js'
import { createTransport, localBaseUrl, TransportError } from './transport.js'
import { validateResponse } from './validation.js'
import { validRiskClock, type NativeRiskObservation } from './native-risk.js'
import {
  matchesVenueHistory,
  venueHistoryParams,
  type VenueHistoryQuery,
  type VenueHistoryView,
} from './venue-history.js'

export type DemoOwnerStatus = components['schemas']['DemoOwnerStatus']
export type DemoTradingBook = components['schemas']['DemoTradingBook']
export type DemoCommand = components['schemas']['DemoCommand']
export type DemoObservation<T> = { ok: true; status: 200; data: T } | ClientFailure
type Responses = components['schemas'] & {
  NativeRiskObservation: NativeRiskObservation
  VenueHistoryView: VenueHistoryView
}
type Schema = 'DemoOwnerStatus' | 'DemoTradingBook' | 'DemoCommand' | 'NativeRiskObservation' | 'VenueHistoryView'
type Options = Pick<ClientOptions, 'fetch' | 'serviceCapability'> & { baseUrl: string; sessionId: string }
const currentCapture = (at: number) => at <= Date.now() + 1000 && Date.now() - at <= 30_000

/** Read one protected Demo owner with only its same-user observation capability. */
export function createDemoReadClient(options: Options) {
  const origin = localBaseUrl(options.baseUrl)
  const { sessionId, serviceCapability } = options
  if (!/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/u.test(sessionId)) throw new Error('invalid_config')
  const transport = createTransport(options.fetch ?? globalThis.fetch, 3000, 192 * 1024)

  async function read<T extends Schema>(
    path: keyof paths,
    schema: T,
    { signal }: RequestOptions,
    requestId?: string,
    query?: URLSearchParams,
  ): Promise<DemoObservation<Responses[T]>> {
    if (!serviceCapability) return { ok: false, code: 'capability_unavailable' }
    try {
      const endpoint = requestId === undefined ? path : path.replace('{request_id}', encodeURIComponent(requestId))
      const url = new URL(endpoint, origin)
      if (query !== undefined) url.search = query.toString()
      const response = await transport.fetch(new Request(url, signal ? { signal } : {}), {
        origin,
        capability: serviceCapability,
      })
      const status = response.status
      if (status !== 200) {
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
      const value: unknown = await response.json()
      if (!validateResponse(schema, value) || value.environment !== 'demo' || value.session_id !== sessionId) {
        return { ok: false, status, code: 'invalid_response' }
      }
      return { ok: true, status: 200, data: value }
    } catch (error: unknown) {
      return { ok: false, code: error instanceof TransportError ? error.code : 'invalid_response' }
    }
  }

  async function receipt(
    path: '/api/v1/demo/commands/{request_id}' | '/api/v1/demo/cancellations/{request_id}',
    requestId: string,
    options: RequestOptions,
  ): Promise<DemoObservation<DemoCommand>> {
    if (!/^[A-Za-z0-9_.:-]{1,128}$/u.test(requestId) || requestId === '.' || requestId === '..') {
      return { ok: false, code: 'invalid_request' }
    }
    const result = await read(path, 'DemoCommand', options, requestId)
    return result.ok && result.data.request_id !== requestId
      ? { ok: false, status: 200, code: 'invalid_response' }
      : result
  }

  return {
    async status(options: RequestOptions = {}): Promise<DemoObservation<DemoOwnerStatus>> {
      const result = await read(
        '/api/v1/demo/status',
        'DemoOwnerStatus',
        options,
        undefined,
        new URLSearchParams({ include_entry_control: 'true' }),
      )
      const entry = result.ok ? result.data.entry_control : null
      if (
        result.ok &&
        (result.data.protected !== true ||
          (entry != null &&
            (entry.frozen !== (entry.mode !== 'open') || (entry.cancellation_enabled && !entry.control_enabled))) ||
          (result.data.ready &&
            (!result.data.private_stream_healthy ||
              result.data.queued_events !== 0 ||
              !result.data.reconciliation_complete ||
              result.data.reconciliation_failed ||
              result.data.reconciliation_revision <= 0)))
      ) {
        return { ok: false, status: 200, code: 'invalid_response' }
      }
      return result
    },
    async book(options: RequestOptions = {}): Promise<DemoObservation<DemoTradingBook>> {
      const result = await read('/api/v1/demo/book', 'DemoTradingBook', options)
      if (
        result.ok &&
        (result.data.protected !== true ||
          result.data.source !== 'demo_reconciliation' ||
          result.data.valuation_time_ms > result.data.capture_time_ms ||
          result.data.capture_time_ms - result.data.valuation_time_ms > 30_000 ||
          !currentCapture(result.data.capture_time_ms))
      ) {
        return { ok: false, status: 200, code: 'invalid_response' }
      }
      return result
    },
    async risk(options: RequestOptions = {}): Promise<DemoObservation<NativeRiskObservation>> {
      const result = await read('/api/v1/demo/risk', 'NativeRiskObservation', options)
      return result.ok && (!validRiskClock(result.data) || !currentCapture(result.data.capture_time_ms))
        ? { ok: false, status: 200, code: 'invalid_response' }
        : result
    },
    async venueHistory(
      query: VenueHistoryQuery,
      options: RequestOptions = {},
    ): Promise<DemoObservation<VenueHistoryView>> {
      const params = venueHistoryParams(query)
      if (params === null) return { ok: false, code: 'invalid_request' }
      const result = await read('/api/v1/demo/venue-history', 'VenueHistoryView', options, undefined, params)
      return result.ok && !matchesVenueHistory(result.data, query)
        ? { ok: false, status: 200, code: 'invalid_response' }
        : result
    },
    command(requestId: string, options: RequestOptions = {}): Promise<DemoObservation<DemoCommand>> {
      return receipt('/api/v1/demo/commands/{request_id}', requestId, options)
    },
    cancellation(requestId: string, options: RequestOptions = {}): Promise<DemoObservation<DemoCommand>> {
      return receipt('/api/v1/demo/cancellations/{request_id}', requestId, options)
    },
    close() {
      transport.close()
    },
  }
}
