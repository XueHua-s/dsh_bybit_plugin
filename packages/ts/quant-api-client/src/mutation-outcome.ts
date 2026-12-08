import type { ClientErrorCode } from './transport.js'

export interface MutationUncertain<R> {
  ok: false
  code: 'outcome_uncertain'
  cause: ClientErrorCode
  recovery: R
}

const uncertainErrors = new Set<ClientErrorCode>([
  'timeout',
  'network_error',
  'cancelled',
  'closed',
  'response_too_large',
  'invalid_response',
  'redirect_rejected',
  'unavailable',
  'http_error',
])

/** An ambiguous result after dispatch is resolved through owner observations. */
export function mutationOutcome<T extends { ok: true } | { ok: false; code: ClientErrorCode }, R>(
  result: T,
  recovery: R,
): T | MutationUncertain<R> {
  if (!result.ok && uncertainErrors.has(result.code)) {
    return { ok: false, code: 'outcome_uncertain', cause: result.code, recovery }
  }
  return result
}
