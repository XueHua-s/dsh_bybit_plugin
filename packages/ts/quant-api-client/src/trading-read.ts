import createClient from 'openapi-fetch'
import type { components, paths } from './generated/paper-paths.js'
import type { ClientFailure, RequestOptions } from './index.js'
import {
  openTradingEventStream,
  tradingCursorAdvances,
  tradingReadError,
  validTradingCursor,
} from './trading-event-stream.js'
import { createTransport, localBaseUrl, TransportError } from './transport.js'
import { validateResponse, validateRequestId } from './validation.js'

export type TradingReadStatus = components['schemas']['TradingReadStatus']
export type TradingReadScope = components['schemas']['TradingReadScope']
export type TradingAccount = components['schemas']['TradingAccount']
export type TradingPositions = components['schemas']['TradingPositions']
export type TradingOrders = components['schemas']['TradingOrders']
export type TradingEvent = components['schemas']['TradingEvent']
export type TradingEventPage = components['schemas']['TradingEventPage']
type Scope = Pick<TradingReadStatus, 'environment' | 'session_id'>
type TradingReadResult<T> = { ok: true; status: 200; data: T } | ClientFailure
type EventOptions = RequestOptions & { after?: string }

function requestSignal({ signal }: RequestOptions) {
  return signal ? { signal } : {}
}

interface TradingReadOptions {
  baseUrl: string
  environment: Scope['environment']
  sessionId: string
  serviceCapability: () => string | Promise<string>
  fetch?: typeof globalThis.fetch
}

type TradingReadSchema =
  | 'TradingReadStatus'
  | 'TradingAccount'
  | 'TradingPositions'
  | 'TradingOrders'
  | 'TradingEventPage'

/** Observe one owner over its private loopback endpoint using the generated contract. */
export function createTradingReadClient(options: TradingReadOptions) {
  const origin = localBaseUrl(options.baseUrl)
  const { sessionId, environment, serviceCapability } = options
  if (
    !validateRequestId(sessionId) ||
    !['internal_paper', 'demo', 'testnet', 'mainnet'].includes(environment) ||
    typeof serviceCapability !== 'function'
  )
    throw new TransportError('invalid_config')

  const fetcher = options.fetch ?? globalThis.fetch
  const transport = createTransport(fetcher, 3000, 192 * 1024)
  const lifetime = new AbortController()
  const client = createClient<paths>({
    baseUrl: origin,
    fetch: (request) => transport.fetch(request, { origin, capability: serviceCapability }),
    redirect: 'manual',
  })
  const matches = (scope: Scope) => scope.environment === environment && scope.session_id === sessionId

  function validPage(page: TradingEventPage, after?: string): boolean {
    if (!matches(page.status) || !validTradingCursor(page.next_cursor)) return false
    if (after === undefined) return !page.has_more && page.events.length === 0
    let cursor = after
    for (const event of page.events) {
      if (!tradingCursorAdvances(cursor, event.cursor)) return false
      cursor = event.cursor
    }
    return page.next_cursor === cursor && (!page.has_more || page.events.length > 0)
  }

  async function query<T extends TradingReadSchema>(
    schema: T,
    send: () => Promise<{ response: Response; data?: unknown }>,
    check: (data: components['schemas'][T]) => boolean,
  ): Promise<TradingReadResult<components['schemas'][T]>> {
    try {
      const result = await send()
      const status = result.response.status
      if (status !== 200) return { ok: false, status, code: tradingReadError(status) }
      const data: unknown = result.data
      if (!validateResponse(schema, data) || !check(data)) return { ok: false, status, code: 'invalid_response' }
      return { ok: true, status, data }
    } catch (error: unknown) {
      return { ok: false, code: error instanceof TransportError ? error.code : 'invalid_response' }
    }
  }

  return {
    status: (request: RequestOptions = {}) =>
      query('TradingReadStatus', () => client.GET('/api/v1/bybit/status', requestSignal(request)), matches),
    account: (request: RequestOptions = {}) =>
      query(
        'TradingAccount',
        () => client.GET('/api/v1/account', requestSignal(request)),
        (data) => matches(data.scope),
      ),
    positions: (request: RequestOptions = {}) =>
      query(
        'TradingPositions',
        () => client.GET('/api/v1/positions', requestSignal(request)),
        (data) => matches(data.scope),
      ),
    orders: (request: RequestOptions = {}) =>
      query(
        'TradingOrders',
        () => client.GET('/api/v1/orders', requestSignal(request)),
        (data) => matches(data.scope),
      ),
    async events({ after, ...request }: EventOptions = {}): Promise<TradingReadResult<TradingEventPage>> {
      if (after !== undefined && !validTradingCursor(after)) return { ok: false, code: 'invalid_request' }
      const signal = requestSignal(request)
      return query(
        'TradingEventPage',
        () =>
          client.GET('/api/v1/events', { ...signal, ...(after === undefined ? {} : { params: { query: { after } } }) }),
        (data) => validPage(data, after),
      )
    },
    /** The caller saves the last processed cursor for the next connection. */
    subscribe({ after, signal }: EventOptions = {}) {
      if (after !== undefined && !validTradingCursor(after)) throw new TransportError('invalid_request')
      const endpoint = new URL('/api/v1/events', origin)
      if (after !== undefined) endpoint.searchParams.set('after', after)
      const subscription = new AbortController()
      const cancel = () => subscription.abort(new TransportError('cancelled'))
      const combined = AbortSignal.any([lifetime.signal, subscription.signal])
      async function* feed() {
        if (signal?.aborted) cancel()
        else signal?.addEventListener('abort', cancel, { once: true })
        try {
          yield* openTradingEventStream(endpoint, fetcher, serviceCapability, combined, matches, after)
        } finally {
          signal?.removeEventListener('abort', cancel)
        }
      }
      return feed()
    },
    close() {
      transport.close()
      lifetime.abort(new TransportError('closed'))
    },
  }
}
