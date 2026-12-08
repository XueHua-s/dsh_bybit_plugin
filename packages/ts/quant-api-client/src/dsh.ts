import createClient from 'openapi-fetch'
import type { components, paths } from './generated/dsh-paths.js'
import type { ClientFailure, RequestOptions } from './index.js'
import { createTransport, localBaseUrl, TransportError } from './transport.js'
import { validateResponse } from './validation.js'

type Schemas = components['schemas']
type DshShape = 'DshConnectAction' | 'DshOAuthStatus' | 'DshOAuthAttempt' | 'DshAgentStatus' | 'DshDecisionResponse'
type DshSuccess<T> = { ok: true; status: 200; data: T }
type DshResult<T> = DshSuccess<T> | ClientFailure
export type DshConnectAction = Schemas['DshConnectAction']
export type DshOAuthAttempt = Schemas['DshOAuthAttempt']
export type DshOAuthStatus = Schemas['DshOAuthStatus']
export type DshAgentStatus = Schemas['DshAgentStatus']
export type DshDecisionResponse = Schemas['DshDecisionResponse']
export type DshDecisionQuery = NonNullable<paths['/api/v1/decisions']['get']['parameters']['query']>
export type { paths as DshPaths }

export function validateDshApiValue<T extends DshShape>(shape: T, value: unknown): value is Schemas[T] {
  return validateResponse(shape, value)
}

const failures = new Map<number, ClientFailure['code']>([
  [401, 'authentication_required'],
  [403, 'forbidden'],
  [404, 'not_found'],
  [409, 'conflict'],
  [422, 'invalid_request'],
  [503, 'unavailable'],
])

/** Use the signed DSH cookie of the current Web authority through the caller's fetch implementation. */
export function createDshApiClient(options: { baseUrl: string; fetch?: typeof globalThis.fetch }) {
  const origin = localBaseUrl(options.baseUrl)
  const transport = createTransport(options.fetch ?? globalThis.fetch, 6000, 128 * 1024)
  const client = createClient<paths>({
    baseUrl: origin,
    fetch: (request) => transport.fetch(request),
    credentials: 'same-origin',
    cache: 'no-store',
    redirect: 'manual',
  })
  type ResponseOf = { response: Response; data?: unknown }
  async function invoke<T>(
    send: () => Promise<ResponseOf>,
    valid: (value: unknown) => value is T,
  ): Promise<DshResult<T>> {
    try {
      const { data, response } = await send()
      if (response.status !== 200)
        return { ok: false, status: response.status, code: failures.get(response.status) ?? 'http_error' }
      if (!valid(data)) return { ok: false, code: 'invalid_response', status: 200 }
      return { ok: true, data, status: 200 }
    } catch (error: unknown) {
      return { ok: false, code: error instanceof TransportError ? error.code : 'invalid_response' }
    }
  }
  const signal = (options: RequestOptions) => (options.signal === undefined ? {} : { signal: options.signal })
  return {
    agents(options: RequestOptions = {}) {
      return invoke(
        () => client.GET('/api/v1/agents/status', signal(options)),
        (value): value is DshAgentStatus => validateDshApiValue('DshAgentStatus', value),
      )
    },
    decisions(query: DshDecisionQuery = {}, options: RequestOptions = {}) {
      return invoke(
        () => client.GET('/api/v1/decisions', { params: { query }, ...signal(options) }),
        (value): value is DshDecisionResponse =>
          validateDshApiValue('DshDecisionResponse', value) && value.source === (query.source ?? 'local_simulation'),
      )
    },
    oauthStatus(attempt?: string, options: RequestOptions = {}) {
      return invoke(
        () =>
          client.GET('/api/bybit-quant/oauth', {
            params: { query: attempt === undefined ? {} : { attempt } },
            ...signal(options),
          }),
        (value): value is DshOAuthStatus | DshOAuthAttempt =>
          attempt === undefined
            ? validateDshApiValue('DshOAuthStatus', value)
            : validateDshApiValue('DshOAuthAttempt', value) && value.attempt === attempt,
      )
    },
    async connect(action: DshConnectAction, options: RequestOptions = {}): Promise<DshResult<DshOAuthAttempt>> {
      if (!validateDshApiValue('DshConnectAction', action)) return { ok: false, code: 'invalid_request' }
      return invoke(
        () =>
          client.POST('/api/v1/bybit/connect', {
            body: action,
            params: { header: { 'x-bybit-quant-oauth': '1' } },
            ...signal(options),
          }),
        (value): value is DshOAuthAttempt =>
          validateDshApiValue('DshOAuthAttempt', value) &&
          (action.action === 'begin' || value.attempt === action.attempt),
      )
    },
    close: transport.close,
  }
}
