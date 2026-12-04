import type { components } from './generated/demo-paths.js'
import type { ClientOptions, RequestOptions } from './index.js'
import type { DemoObservation } from './demo.js'
import { mutationOutcome, type MutationUncertain } from './mutation-outcome.js'
import { createTransport, localBaseUrl, TransportError } from './transport.js'
import { validateResponse } from './validation.js'

export type DemoEntryReceipt = components['schemas']['DemoEntryReceipt']
export type DemoEntryAction = DemoEntryReceipt['action']
export type DemoEntryResult = DemoObservation<DemoEntryReceipt> | MutationUncertain<{ action: 'query_status' }>
type Options = Pick<ClientOptions, 'fetch' | 'serviceCapability'> & { baseUrl: string; sessionId: string }
const id = /^[A-Za-z0-9_.:-]{1,128}$/u

/** Only the separately configured Demo control principal may reach this endpoint. */
export function createDemoControlClient(options: Options) {
  const origin = localBaseUrl(options.baseUrl)
  if (!id.test(options.sessionId) || options.sessionId === '.' || options.sessionId === '..')
    throw new Error('invalid_config')
  const transport = createTransport(options.fetch ?? globalThis.fetch, 5000, 16_384)
  return {
    async changeEntry(
      action: DemoEntryAction,
      requestId: string,
      request: RequestOptions = {},
    ): Promise<DemoEntryResult> {
      if (!id.test(requestId) || requestId === '.' || requestId === '..' || (action !== 'freeze' && action !== 'stop'))
        return { ok: false, code: 'invalid_request' }
      if (!options.serviceCapability) return { ok: false, code: 'capability_unavailable' }
      if (request.signal?.aborted) return { ok: false, code: 'cancelled' }
      let result: DemoObservation<DemoEntryReceipt>
      try {
        const response = await transport.fetch(
          new Request(new URL('/api/v1/demo/entry-control', origin), {
            method: 'POST',
            headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ environment: 'demo', session_id: options.sessionId, request_id: requestId, action }),
            ...(request.signal === undefined ? {} : { signal: request.signal }),
          }),
          { origin, capability: options.serviceCapability },
        )
        const status = response.status
        if (status !== 200) {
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
          result = { ok: false, status, code }
        } else {
          const value: unknown = await response.json()
          result =
            !validateResponse('DemoEntryReceipt', value) ||
            value.environment !== 'demo' ||
            value.session_id !== options.sessionId ||
            value.request_id !== requestId ||
            value.action !== action ||
            value.entry_revision < value.applied_revision ||
            (value.entry_revision === value.applied_revision && value.entry_mode !== action)
              ? { ok: false, status, code: 'invalid_response' }
              : { ok: true, status: 200, data: value }
        }
      } catch (error: unknown) {
        result = { ok: false, code: error instanceof TransportError ? error.code : 'invalid_response' }
      }
      return mutationOutcome(result, { action: 'query_status' } as const)
    },
    close() {
      transport.close()
    },
  }
}
