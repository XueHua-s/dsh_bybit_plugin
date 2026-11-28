import { BybitError } from './bybit-error.js'

/** Split a fetch failure into a readable message. */
function describeTransportError(error: unknown, endpoint: string): string {
  const named = error as { name?: string; message?: string; cause?: { code?: string; message?: string } }
  if (named?.name === 'AbortError' || named?.name === 'TimeoutError') {
    return `request to ${endpoint} was cancelled or timed out`
  }
  const cause = named?.cause?.code ?? named?.cause?.message ?? named?.message
  return `cannot reach ${endpoint} (${cause ?? 'unknown network error'})`
}

/** Send one read and unwrap the venue envelope. */
export async function requestBybitEnvelope({
  url,
  base,
  path,
  method,
  headers,
  signal: composed,
  recordMetric,
}: {
  url: string
  base: string
  path: string
  method: 'GET'
  headers: Record<string, string>
  signal: AbortSignal
  recordMetric: (ok: boolean) => void
}): Promise<Record<string, unknown>> {
  let response: Response
  try {
    response = await fetch(url, { method, headers, signal: composed, redirect: 'error' })
  } catch (error) {
    recordMetric(false)
    throw new BybitError(describeTransportError(error, base), { endpoint: path })
  }

  const text = await response.text()
  let payload: Record<string, unknown>
  try {
    payload = JSON.parse(text) as Record<string, unknown>
  } catch {
    recordMetric(false)
    throw new BybitError(`Bybit returned a non-JSON response (HTTP ${String(response.status)})`, {
      endpoint: path,
      status: response.status,
    })
  }
  if (payload.retCode !== 0 || !response.ok) {
    recordMetric(false)
    throw new BybitError(
      `Bybit ${path} failed: ${String(payload.retMsg ?? 'unknown error')} (retCode ${String(payload.retCode)})`,
      {
        retCode: Number(payload.retCode),
        retMsg: String(payload.retMsg ?? ''),
        endpoint: path,
        status: response.status,
      },
    )
  }
  recordMetric(true)
  return (payload.result ?? {}) as Record<string, unknown>
}
