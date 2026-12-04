import type { components, paths } from './generated/paper-paths.js'
import { TransportError } from './transport.js'
import type { ClientErrorCode, createTransport } from './transport.js'
import { validateRequestId, validateResponse } from './validation.js'
import { mutationOutcome } from './mutation-outcome.js'
import type { MutationUncertain } from './mutation-outcome.js'

export type PaperStatus = components['schemas']['PaperStatus']
export type TradingBook = components['schemas']['TradingBook']
export type PaperRiskObservation = components['schemas']['PaperRiskObservation']
export type PaperSessionRequest = components['schemas']['SessionRequest']
export type PaperSubmitRequest = components['schemas']['SubmitRequest']
export type PaperCommand = components['schemas']['CommandResponse']
export type PaperFixtureSnapshot = components['schemas']['FixtureSnapshot']
export type PaperAiCycleRequest = components['schemas']['DecisionRequest']
export type PaperAiCycleReceipt = components['schemas']['CycleReceipt']
export interface PaperFailure {
  ok: false
  code: ClientErrorCode
  status?: number
}
/** Query this original identity or owner status before submitting any further control. */
export type PaperUncertain = MutationUncertain<
  { action: 'query_request'; request_id: string } | { action: 'query_status' }
>
export type PaperResult<T, S extends number = 200> = { ok: true; status: S; data: T } | PaperFailure
export interface PaperApi {
  status(options?: { signal?: AbortSignal }): Promise<PaperResult<PaperStatus>>
  book(options?: { signal?: AbortSignal }): Promise<PaperResult<TradingBook>>
  risk(options?: { signal?: AbortSignal }): Promise<PaperResult<PaperRiskObservation>>
  start(
    input: PaperSessionRequest,
    options?: { signal?: AbortSignal },
  ): Promise<PaperResult<PaperStatus> | PaperUncertain>
  stop(
    input: PaperSessionRequest,
    options?: { signal?: AbortSignal },
  ): Promise<PaperResult<PaperStatus> | PaperUncertain>
  emergencyStop(
    input: PaperSessionRequest,
    options?: { signal?: AbortSignal },
  ): Promise<PaperResult<PaperStatus> | PaperUncertain>
  submit(
    input: PaperSubmitRequest,
    options?: { signal?: AbortSignal },
  ): Promise<PaperResult<PaperCommand, 202> | PaperUncertain>
  command(commandId: string, options?: { signal?: AbortSignal }): Promise<PaperResult<PaperCommand>>
  request(requestId: string, options?: { signal?: AbortSignal }): Promise<PaperResult<PaperCommand>>
  fixture(fixtureId: string, options?: { signal?: AbortSignal }): Promise<PaperResult<PaperFixtureSnapshot>>
  cycle(
    input: PaperAiCycleRequest,
    options?: { signal?: AbortSignal },
  ): Promise<PaperResult<PaperAiCycleReceipt, 202> | PaperUncertain>
  cycleRequest(requestId: string, options?: { signal?: AbortSignal }): Promise<PaperResult<PaperAiCycleReceipt>>
}

function httpCode(status: number): ClientErrorCode {
  switch (status) {
    case 401:
      return 'authentication_required'
    case 403:
      return 'forbidden'
    case 404:
      return 'not_found'
    case 409:
      return 'conflict'
    case 422:
      return 'invalid_request'
    case 503:
      return 'unavailable'
    default:
      return 'http_error'
  }
}

/** Owns the paper wire boundary and ambiguity policy. No mutation is ever retried. */
export function createPaperApi(
  baseUrl: string,
  transport: ReturnType<typeof createTransport>,
  capability?: () => string | Promise<string>,
): PaperApi {
  async function send<
    T extends
      | 'PaperStatus'
      | 'TradingBook'
      | 'PaperRiskObservation'
      | 'CommandResponse'
      | 'FixtureSnapshot'
      | 'CycleReceipt',
    S extends 200 | 202,
  >(
    path: keyof paths,
    schema: T,
    expectedStatus: S,
    signal?: AbortSignal,
    body?: PaperSessionRequest | PaperAiCycleRequest,
    pathId?: string,
  ): Promise<PaperResult<components['schemas'][T], S>> {
    if (!capability) return { ok: false, code: 'capability_unavailable' }
    try {
      const response = await transport.fetch(
        new Request(`${baseUrl}${path.replace(/\{[^}]+\}/u, () => encodeURIComponent(pathId ?? ''))}`, {
          method: body ? 'POST' : 'GET',
          headers: { accept: 'application/json', ...(body ? { 'content-type': 'application/json' } : {}) },
          ...(body ? { body: JSON.stringify(body) } : {}),
          ...(signal ? { signal } : {}),
        }),
        { origin: baseUrl, capability },
      )
      const value: unknown = await response.json()
      if (response.status !== expectedStatus) {
        if (![401, 403, 404, 409, 422, 503].includes(response.status) || !validateResponse('PaperError', value))
          return { ok: false, code: 'invalid_response', status: response.status }
        // Never return supplied validation inputs or server error strings to a caller.
        return { ok: false, code: httpCode(response.status), status: response.status }
      }
      if (!validateResponse(schema, value)) return { ok: false, code: 'invalid_response', status: response.status }
      return { ok: true, status: expectedStatus, data: value }
    } catch (error: unknown) {
      return { ok: false, code: error instanceof TransportError ? error.code : 'invalid_response' }
    }
  }
  async function sessionControl(
    path: '/api/v1/trading/start' | '/api/v1/trading/stop' | '/api/v1/trading/emergency-stop',
    input: PaperSessionRequest,
    signal?: AbortSignal,
  ): Promise<PaperResult<PaperStatus> | PaperUncertain> {
    if (!validateResponse('SessionRequest', input)) return { ok: false, code: 'invalid_request' }
    const sessionId = input.session_id
    const recovery = { action: 'query_status' } as const
    const result = await send(path, 'PaperStatus', 200, signal, input)
    if (result.ok && result.data.session_id !== sessionId)
      return mutationOutcome({ ok: false as const, code: 'invalid_response' as const }, recovery)
    return mutationOutcome(result, recovery)
  }
  return {
    status: (options = {}) => send('/api/v1/trading/status', 'PaperStatus', 200, options.signal),
    async book(options = {}) {
      const result = await send('/api/v1/trading/book', 'TradingBook', 200, options.signal)
      return result.ok && result.data.environment !== 'internal_paper'
        ? { ok: false, code: 'invalid_response' }
        : result
    },
    risk: (options = {}) => send('/api/v1/trading/risk', 'PaperRiskObservation', 200, options.signal),
    start: (input, options = {}) => sessionControl('/api/v1/trading/start', input, options.signal),
    stop: (input, options = {}) => sessionControl('/api/v1/trading/stop', input, options.signal),
    emergencyStop: (input, options = {}) => sessionControl('/api/v1/trading/emergency-stop', input, options.signal),
    async submit(input, options = {}) {
      if (!validateResponse('SubmitRequest', input)) return { ok: false, code: 'invalid_request' }
      // Capture identity before awaiting a private provider; callers can mutate their DTO.
      const requestId = input.request_id
      const sessionId = input.session_id
      const result = await send('/api/v1/trading/commands', 'CommandResponse', 202, options.signal, input)
      if (result.ok && result.data.session_id !== sessionId)
        return mutationOutcome(
          { ok: false as const, code: 'invalid_response' as const },
          { action: 'query_request' as const, request_id: requestId },
        )
      return mutationOutcome(result, { action: 'query_request' as const, request_id: requestId })
    },
    async command(commandId, options = {}) {
      if (!validateRequestId(commandId)) return Promise.resolve({ ok: false, code: 'invalid_request' })
      const result = await send(
        '/api/v1/trading/commands/{command_id}',
        'CommandResponse',
        200,
        options.signal,
        undefined,
        commandId,
      )
      return result.ok && result.data.command_id !== commandId
        ? { ok: false, code: 'invalid_response', status: 200 }
        : result
    },
    request(requestId, options = {}) {
      if (!validateRequestId(requestId)) return Promise.resolve({ ok: false, code: 'invalid_request' })
      return send(
        '/api/v1/trading/commands/by-request/{request_id}',
        'CommandResponse',
        200,
        options.signal,
        undefined,
        requestId,
      )
    },
    fixture(fixtureId, options = {}) {
      if (!validateRequestId(fixtureId)) return Promise.resolve({ ok: false, code: 'invalid_request' })
      return send('/api/v1/trading/fixtures/{fixture_id}', 'FixtureSnapshot', 200, options.signal, undefined, fixtureId)
    },
    async cycle(input, options = {}) {
      if (!validateResponse('DecisionRequest', input)) return { ok: false, code: 'invalid_request' }
      const requestId = input.request_id
      const payloadDigest = input.payload_digest
      const result = await send('/api/v1/trading/ai-cycles', 'CycleReceipt', 202, options.signal, input)
      if (result.ok && (result.data.request_id !== requestId || result.data.payload_digest !== payloadDigest)) {
        return mutationOutcome(
          { ok: false as const, code: 'invalid_response' as const },
          { action: 'query_request' as const, request_id: requestId },
        )
      }
      return mutationOutcome(result, { action: 'query_request' as const, request_id: requestId })
    },
    async cycleRequest(requestId, options = {}) {
      if (!validateRequestId(requestId)) return Promise.resolve({ ok: false, code: 'invalid_request' })
      const result = await send(
        '/api/v1/trading/ai-cycles/by-request/{request_id}',
        'CycleReceipt',
        200,
        options.signal,
        undefined,
        requestId,
      )
      return result.ok && result.data.request_id !== requestId
        ? { ok: false, code: 'invalid_response', status: 200 }
        : result
    },
  }
}
