import type { components, paths } from './generated/mainnet-paths.js'
import type { ClientFailure, ClientOptions, RequestOptions } from './index.js'
import { createTransport, localBaseUrl, TransportError } from './transport.js'
import { validateResponse } from './validation.js'
import { validRiskClock } from './native-risk.js'
import type { NativeRiskObservation } from './native-risk.js'
import {
  matchesVenueHistory,
  venueHistoryParams,
  type VenueHistoryQuery,
  type VenueHistoryView,
} from './venue-history.js'

export type MainnetOwnerStatus = components['schemas']['MainnetOwnerStatus']
export type MainnetTradingBook = components['schemas']['MainnetTradingBook']
export type MainnetObservation<T> = { ok: true; status: 200; data: T } | ClientFailure
type Schema = 'MainnetOwnerStatus' | 'MainnetTradingBook' | 'NativeRiskObservation' | 'VenueHistoryView'
type Options = Pick<ClientOptions, 'fetch' | 'serviceCapability'> & { baseUrl: string; sessionId: string }

/** A bounded observation client for one configured Mainnet owner and loopback origin. */
export function createMainnetReadClient(options: Options) {
  const origin = localBaseUrl(options.baseUrl)
  const { sessionId, serviceCapability } = options
  if (!/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/u.test(sessionId)) throw new Error('invalid_config')
  const fetcher = options.fetch ?? globalThis.fetch
  const transport = createTransport(fetcher, 3000, 65536)
  const books = createTransport(fetcher, 3000, 192 * 1024)
  const history = createTransport(fetcher, 5000, 65536)

  async function read<T extends Schema>(
    path: keyof paths,
    schema: T,
    { signal }: RequestOptions,
    query?: URLSearchParams,
  ): Promise<MainnetObservation<components['schemas'][T]>> {
    if (!serviceCapability) return { ok: false, code: 'capability_unavailable' }
    try {
      const url = new URL(path, origin)
      if (query !== undefined) url.search = query.toString()
      const request = new Request(url, signal ? { signal } : {})
      const source = schema === 'VenueHistoryView' ? history : schema === 'MainnetTradingBook' ? books : transport
      const response = await source.fetch(request, { origin, capability: serviceCapability })
      const status = response.status
      const value: unknown = await response.json()
      if (status !== 200) {
        const code =
          status === 401
            ? 'authentication_required'
            : status === 403
              ? 'forbidden'
              : status === 503
                ? 'unavailable'
                : status === 422 && schema === 'VenueHistoryView'
                  ? 'invalid_request'
                  : 'http_error'
        const errorSchema = schema === 'VenueHistoryView' ? 'VenueHistoryError' : 'MainnetObservationError'
        return { ok: false, status, code: validateResponse(errorSchema, value) ? code : 'invalid_response' }
      }
      if (
        !validateResponse(schema, value) ||
        value.environment !== 'mainnet' ||
        value.session_id !== sessionId ||
        ('protected' in value &&
          (typeof value.protected !== 'boolean' ||
            (!value.protected && (!('reconciliation_complete' in value) || value.reconciliation_complete !== true))))
      ) {
        return { ok: false, status, code: 'invalid_response' }
      }
      return { ok: true, status: 200, data: value }
    } catch (error: unknown) {
      return { ok: false, code: error instanceof TransportError ? error.code : 'invalid_response' }
    }
  }

  return {
    async status(
      options: RequestOptions & { includeStrategyActivity?: boolean } = {},
    ): Promise<MainnetObservation<MainnetOwnerStatus>> {
      const result = await read(
        '/api/v1/mainnet/status',
        'MainnetOwnerStatus',
        options,
        options.includeStrategyActivity ? new URLSearchParams({ include_strategy_activity: 'true' }) : undefined,
      )
      if (
        result.ok &&
        (result.data.protected !== !result.data.order_submission_allowed ||
          typeof result.data.order_submission_allowed !== 'boolean' ||
          (result.data.order_submission_allowed &&
            !(
              result.data.native_state === 'connected' &&
              result.data.reconciliation_complete &&
              typeof result.data.authorized_until_ms === 'number'
            )) ||
          (result.data.reconciliation_fresh &&
            !(
              result.data.private_stream_healthy &&
              result.data.queued_events === 0 &&
              result.data.reconciliation_revision > 0
            )) ||
          (result.data.reconciliation_complete && !result.data.reconciliation_fresh))
      ) {
        return { ok: false, status: 200, code: 'invalid_response' }
      }
      return result
    },
    book(options: RequestOptions = {}): Promise<MainnetObservation<MainnetTradingBook>> {
      return read('/api/v1/mainnet/book', 'MainnetTradingBook', options)
    },
    async risk(options: RequestOptions = {}): Promise<MainnetObservation<NativeRiskObservation>> {
      const result = await read('/api/v1/mainnet/risk', 'NativeRiskObservation', options)
      return result.ok && !validRiskClock(result.data) ? { ok: false, status: 200, code: 'invalid_response' } : result
    },
    async venueHistory(
      query: VenueHistoryQuery,
      options: RequestOptions = {},
    ): Promise<MainnetObservation<VenueHistoryView>> {
      const params = venueHistoryParams(query)
      if (params === null) return { ok: false, code: 'invalid_request' }
      const result = await read('/api/v1/mainnet/venue-history', 'VenueHistoryView', options, params)
      return result.ok && !matchesVenueHistory(result.data, query)
        ? { ok: false, status: 200, code: 'invalid_response' }
        : result
    },
    close() {
      transport.close()
      books.close()
      history.close()
    },
  }
}
