import type { components, paths } from './generated/mainnet-paths.js'
import type { ClientOptions, RequestOptions } from './index.js'
import type { MainnetObservation } from './mainnet.js'
import { mutationOutcome, type MutationUncertain } from './mutation-outcome.js'
import { createTransport, localBaseUrl, TransportError } from './transport.js'
import { validateRequestId, validateResponse } from './validation.js'

type Schema =
  | 'MainnetApprovalPreview'
  | 'MainnetGranted'
  | 'MainnetStopped'
  | 'MainnetEmergencyStopped'
  | 'MainnetPositionExitPreview'
  | 'MainnetPositionExitApproved'
  | 'MainnetStrategyReceipt'
  | 'MainnetStrategyAbandoned'
type Schemas = components['schemas']
export type MainnetApprovalPreview = Schemas['MainnetApprovalPreview']
export type MainnetGranted = Schemas['MainnetGranted']
export type MainnetStopped = Schemas['MainnetStopped']
export type MainnetEmergencyStopped = Schemas['MainnetEmergencyStopped']
export type MainnetPositionExitPreview = Schemas['MainnetPositionExitPreview']
export type MainnetPositionExitApproved = Schemas['MainnetPositionExitApproved']
export type MainnetStrategyRequest = Schemas['MainnetStrategyRequestInput']
export type MainnetStrategyPlan = Schemas['MainnetStrategyPlan']
export type MainnetStrategyReceipt = Schemas['MainnetStrategyReceipt']
type ExitInput = Pick<Schemas['MainnetExitPrepareRequest'], 'symbol' | 'quantity' | 'limit_price' | 'condition'>
export type MainnetControlResult<T> = MainnetObservation<T> | MutationUncertain<{ action: 'query_status' }>
type Options = Pick<ClientOptions, 'fetch' | 'serviceCapability' | 'proposalCapability'> & {
  baseUrl: string
  sessionId: string
}
type Body =
  | Schemas['MainnetRequest']
  | Schemas['MainnetPrepareRequest']
  | Schemas['MainnetConfirmRequest']
  | Schemas['MainnetEmergencyRequest']
  | Schemas['MainnetExitPrepareRequest']
  | Schemas['MainnetStrategyRequestInput']
const invalid = { ok: false, code: 'invalid_request' } as const
const recovery = { action: 'query_status' } as const

// Canonical decimal text avoids rounding reviewed prices via a JavaScript number.
function normalize(value: string): string {
  return value
    .replace(/^0+(?=[0-9])/u, '')
    .replace(/(\.[0-9]*?)0+$/u, '$1')
    .replace(/\.$/u, '')
}

function sameCondition(requested: ExitInput['condition'], preview: MainnetPositionExitPreview): boolean {
  const reviewed = preview.condition
  if (requested == null || reviewed == null) return requested == null && reviewed == null
  const rises = (requested.action === 'stop_loss') === (preview.side === 'buy')
  return (
    reviewed.action === requested.action &&
    normalize(reviewed.trigger_price) === normalize(requested.trigger_price) &&
    reviewed.trigger_direction === (rises ? 'rise' : 'fall')
  )
}

/** Control one operator-configured owner over its dedicated capability. */
export function createMainnetControlClient(options: Options) {
  const origin = localBaseUrl(options.baseUrl)
  const { sessionId, serviceCapability } = options
  if (!/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/u.test(sessionId)) throw new Error('invalid_config')
  const transport = createTransport(options.fetch ?? globalThis.fetch, 5000, 16384)
  const proposalCapability = options.proposalCapability
  const scope = { environment: 'mainnet', session_id: sessionId } as const

  async function post<T extends Schema>(
    path: keyof paths,
    schema: T,
    body: Body,
    { signal }: RequestOptions,
    capability: (() => string | Promise<string>) | undefined = serviceCapability,
  ): Promise<MainnetObservation<Schemas[T]>> {
    if (!capability) return { ok: false, code: 'capability_unavailable' }
    if (signal?.aborted) return { ok: false, code: 'cancelled' }
    if (!validateRequestId(body.request_id)) return invalid
    try {
      const outgoing = new Request(new URL(path, origin), {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(body),
        ...(signal === undefined ? {} : { signal }),
      })
      const response = await transport.fetch(outgoing, { origin, capability })
      const status = response.status
      const value: unknown = await response.json()
      if (status !== 200 && status !== 202) {
        const code =
          status === 401
            ? 'authentication_required'
            : status === 403
              ? 'forbidden'
              : status === 409
                ? 'conflict'
                : status === 422
                  ? 'invalid_request'
                  : status === 503
                    ? 'unavailable'
                    : 'http_error'
        return { ok: false, status, code: validateResponse('MainnetControlError', value) ? code : 'invalid_response' }
      }
      if (
        !validateResponse(schema, value) ||
        value.environment !== scope.environment ||
        value.session_id !== sessionId ||
        !('request_id' in value) ||
        value.request_id !== body.request_id
      ) {
        return { ok: false, status, code: 'invalid_response' }
      }
      return { ok: true, status: 200, data: value }
    } catch (error: unknown) {
      return { ok: false, code: error instanceof TransportError ? error.code : 'invalid_response' }
    }
  }

  return {
    async strategyPlan(opts: RequestOptions = {}) {
      if (!proposalCapability) return { ok: false as const, code: 'capability_unavailable' as const }
      try {
        const response = await transport.fetch(
          new Request(
            new URL('/api/v1/mainnet/strategy-requests/plan', origin),
            opts.signal ? { signal: opts.signal } : {},
          ),
          { origin, capability: proposalCapability },
        )
        const value: unknown = await response.json()
        if (response.status !== 200) return { ok: false as const, status: response.status, code: 'http_error' as const }
        return validateResponse('MainnetStrategyPlan', value) && value.session_id === sessionId
          ? { ok: true as const, status: 200 as const, data: value }
          : { ok: false as const, code: 'invalid_response' as const }
      } catch (error: unknown) {
        return {
          ok: false as const,
          code: error instanceof TransportError ? error.code : ('invalid_response' as const),
        }
      }
    },
    async strategyRequest(input: Schemas['MainnetStrategyRequestInput'], opts: RequestOptions = {}) {
      if (!proposalCapability) return { ok: false as const, code: 'capability_unavailable' as const }
      const result = await post(
        '/api/v1/mainnet/strategy-requests',
        'MainnetStrategyReceipt',
        input,
        opts,
        proposalCapability,
      )
      return result
    },
    async strategyReceipt(requestId: string, opts: RequestOptions = {}) {
      if (!proposalCapability || !validateRequestId(requestId))
        return {
          ok: false as const,
          code: proposalCapability ? ('invalid_request' as const) : ('capability_unavailable' as const),
        }
      try {
        const url = new URL('/api/v1/mainnet/strategy-requests', origin)
        url.searchParams.set('request_id', requestId)
        const response = await transport.fetch(new Request(url, opts.signal ? { signal: opts.signal } : {}), {
          origin,
          capability: proposalCapability,
        })
        const value: unknown = await response.json()
        if (response.status !== 200) {
          const missing =
            response.status === 404 && validateResponse('MainnetControlError', value) && value.detail === 'not_found'
          return {
            ok: false as const,
            status: response.status,
            code: missing ? ('not_found' as const) : ('http_error' as const),
          }
        }
        return validateResponse('MainnetStrategyReceipt', value) &&
          value.session_id === sessionId &&
          value.request_id === requestId
          ? { ok: true as const, status: 200 as const, data: value }
          : { ok: false as const, code: 'invalid_response' as const }
      } catch (error: unknown) {
        return {
          ok: false as const,
          code: error instanceof TransportError ? error.code : ('invalid_response' as const),
        }
      }
    },
    async abandonMissingStrategy(requestId: string, opts: RequestOptions = {}) {
      if (!proposalCapability) return { ok: false as const, code: 'capability_unavailable' as const }
      return post(
        '/api/v1/mainnet/strategy-requests/abandon-missing',
        'MainnetStrategyAbandoned',
        { ...scope, request_id: requestId },
        opts,
        proposalCapability,
      )
    },
    async prepare(
      requestId: string,
      duration: number,
      opts: RequestOptions = {},
    ): Promise<MainnetObservation<MainnetApprovalPreview>> {
      if (!Number.isSafeInteger(duration) || duration < 1) return invalid
      const result = await post(
        '/api/v1/mainnet/activation/prepare',
        'MainnetApprovalPreview',
        {
          ...scope,
          request_id: requestId,
          duration_seconds: duration,
        },
        opts,
      )
      if (
        result.ok &&
        (result.data.duration_seconds !== duration ||
          result.data.symbols.length === 0 ||
          result.data.approval_expires_at_ms <= Date.now())
      ) {
        return { ok: false, code: 'invalid_response' }
      }
      return result
    },
    async confirm(
      preview: MainnetApprovalPreview,
      approvalRef: string,
      opts: RequestOptions = {},
    ): Promise<MainnetControlResult<MainnetGranted>> {
      if (opts.signal?.aborted) return { ok: false, code: 'cancelled' }
      if (
        !validateResponse('MainnetApprovalPreview', preview) ||
        preview.session_id !== sessionId ||
        preview.environment !== scope.environment ||
        preview.approval_expires_at_ms <= Date.now() ||
        !validateRequestId(approvalRef)
      )
        return invalid
      const result = await post(
        '/api/v1/mainnet/activation/confirm',
        'MainnetGranted',
        {
          ...scope,
          request_id: preview.request_id,
          preview_digest: preview.preview_digest,
          approval_ref: approvalRef,
        },
        opts,
      )
      if (result.ok && result.data.generation !== preview.generation) {
        return { ok: false, code: 'outcome_uncertain', cause: 'invalid_response', recovery }
      }
      return mutationOutcome(result, recovery)
    },
    async stop(requestId: string, opts: RequestOptions = {}): Promise<MainnetControlResult<MainnetStopped>> {
      if (opts.signal?.aborted) return { ok: false, code: 'cancelled' }
      const result = await post(
        '/api/v1/mainnet/activation/stop',
        'MainnetStopped',
        { ...scope, request_id: requestId },
        opts,
      )
      return mutationOutcome(result, recovery)
    },
    async emergencyStop(
      requestId: string,
      approvalRef: string,
      opts: RequestOptions = {},
    ): Promise<MainnetControlResult<MainnetEmergencyStopped>> {
      if (opts.signal?.aborted) return { ok: false, code: 'cancelled' }
      if (!validateRequestId(approvalRef)) return invalid
      const result = await post(
        '/api/v1/mainnet/activation/emergency-stop',
        'MainnetEmergencyStopped',
        {
          ...scope,
          request_id: requestId,
          approval_ref: approvalRef,
        },
        opts,
      )
      return mutationOutcome(result, recovery)
    },
    async prepareExit(
      requestId: string,
      input: ExitInput,
      opts: RequestOptions = {},
    ): Promise<MainnetObservation<MainnetPositionExitPreview>> {
      const result = await post(
        '/api/v1/mainnet/position-exit/prepare',
        'MainnetPositionExitPreview',
        {
          ...scope,
          request_id: requestId,
          symbol: input.symbol,
          quantity: input.quantity,
          limit_price: input.limit_price,
          ...(input.condition == null ? {} : { condition: input.condition }),
        },
        opts,
      )
      if (
        result.ok &&
        (result.data.symbol !== input.symbol ||
          normalize(result.data.quantity) !== normalize(input.quantity) ||
          normalize(result.data.limit_price) !== normalize(input.limit_price) ||
          !sameCondition(input.condition, result.data) ||
          result.data.approval_expires_at_ms <= Date.now())
      ) {
        return { ok: false, code: 'invalid_response' }
      }
      return result
    },
    async confirmExit(
      preview: MainnetPositionExitPreview,
      approvalRef: string,
      opts: RequestOptions = {},
    ): Promise<MainnetControlResult<MainnetPositionExitApproved>> {
      if (opts.signal?.aborted) return { ok: false, code: 'cancelled' }
      if (
        !validateResponse('MainnetPositionExitPreview', preview) ||
        preview.session_id !== sessionId ||
        preview.environment !== scope.environment ||
        preview.approval_expires_at_ms <= Date.now() ||
        !validateRequestId(approvalRef)
      )
        return invalid
      const result = await post(
        '/api/v1/mainnet/position-exit/confirm',
        'MainnetPositionExitApproved',
        {
          ...scope,
          request_id: preview.request_id,
          preview_digest: preview.preview_digest,
          approval_ref: approvalRef,
        },
        opts,
      )
      return mutationOutcome(result, recovery)
    },
    close: transport.close,
  }
}
