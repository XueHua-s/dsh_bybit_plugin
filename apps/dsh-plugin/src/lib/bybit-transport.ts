import { BybitError, BybitReadRateLimit } from './bybit-error.js'
import type { BybitReadLimits } from './bybit-read-limits.js'
import { record, requireWire } from './bybit-read-wire.js'

const forbiddenPrefixLimit = 4_096
const frequencyBan = /\baccess too frequent\b/iu

async function readForbidden(response: Response): Promise<{ prefix: string; tooFrequent: boolean }> {
  const reader = response.body?.getReader()
  if (reader === undefined) return { prefix: '', tooFrequent: false }

  const decoder = new TextDecoder()
  let prefix = ''
  let remaining = forbiddenPrefixLimit
  try {
    while (remaining > 0) {
      const { done, value } = await reader.read()
      if (done) return { prefix: prefix + decoder.decode(), tooFrequent: false }
      prefix += decoder.decode(value.subarray(0, remaining), { stream: true })
      if (frequencyBan.test(prefix)) return { prefix, tooFrequent: true }
      remaining -= value.byteLength
    }
    return { prefix, tooFrequent: false }
  } finally {
    void reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}

/** Send one read and unwrap the venue envelope. */
export async function requestBybitEnvelope({
  url,
  path,
  method,
  headers,
  signal,
  readLimits,
  recordMetric,
}: {
  url: string
  path: string
  method: 'GET'
  headers: Record<string, string>
  signal: AbortSignal
  readLimits: BybitReadLimits
  recordMetric: (ok: boolean) => void
}): Promise<Record<string, unknown>> {
  if (signal.aborted) throw new BybitError('Bybit request cancelled or timed out', { endpoint: path })

  try {
    let response: Response | undefined
    let body: unknown
    let observeLimit: ReturnType<BybitReadLimits['admit']>
    try {
      observeLimit = readLimits.admit(new URL(url), headers['X-BAPI-API-KEY'])
      response = await fetch(url, { method, headers, signal, redirect: 'error' })
      if (response.status === 429) {
        void response.body?.cancel().catch(() => {})
        observeLimit(response)
      }
      if (response.status === 403) {
        const { prefix, tooFrequent } = await readForbidden(response)
        observeLimit(response, { frequencyBan: tooFrequent })
        body = JSON.parse(prefix) as unknown
      } else {
        body = await response.json()
      }
    } catch (error) {
      if (error instanceof BybitReadRateLimit) throw error
      throw new BybitError(signal.aborted ? 'Bybit request cancelled or timed out' : 'Bybit response was unavailable', {
        endpoint: path,
        ...(response === undefined ? {} : { status: response.status }),
      })
    }

    const payload = record(body)
    const code = payload.retCode
    const retCode = typeof code === 'number' && Number.isSafeInteger(code) ? code : undefined
    observeLimit(response, { retCode })
    if (!response.ok || (retCode !== undefined && retCode !== 0)) {
      throw new BybitError('Bybit rejected the request', {
        endpoint: path,
        status: response.status,
        ...(retCode === undefined || retCode === 0 ? {} : { retCode }),
      })
    }
    requireWire(retCode === 0)
    const result = record(payload.result ?? {})
    recordMetric(true)
    return result
  } catch (error) {
    if (!(error instanceof BybitReadRateLimit && error.outcome === 'cooldown')) recordMetric(false)
    throw error
  }
}
