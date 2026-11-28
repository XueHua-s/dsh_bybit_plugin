import type { components, paths } from './generated/demo-paths.js'
import type { ClientFailure, ClientOptions, RequestOptions } from './index.js'
import { createTransport, localBaseUrl, TransportError } from './transport.js'
import { validateResponse } from './validation.js'

export type DemoOwnerStatus = components['schemas']['DemoOwnerStatus']
export type DemoTradingBook = components['schemas']['DemoTradingBook']
export type DemoCommand = components['schemas']['DemoCommand']
type DemoObservation<T> = { ok: true; status: 200; data: T } | ClientFailure
type Schema = 'DemoOwnerStatus' | 'DemoTradingBook' | 'DemoCommand'
type Options = Pick<ClientOptions, 'fetch' | 'serviceCapability'> & { baseUrl: string; sessionId: string }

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
  ): Promise<DemoObservation<components['schemas'][T]>> {
    if (!serviceCapability) return { ok: false, code: 'capability_unavailable' }
    try {
      const endpoint = requestId === undefined ? path : path.replace('{request_id}', encodeURIComponent(requestId))
      const response = await transport.fetch(new Request(new URL(endpoint, origin), signal ? { signal } : {}), {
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
      const result = await read('/api/v1/demo/status', 'DemoOwnerStatus', options)
      if (
        result.ok &&
        (result.data.protected !== true ||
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
          result.data.valuation_time_ms > result.data.capture_time_ms)
      ) {
        return { ok: false, status: 200, code: 'invalid_response' }
      }
      return result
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
