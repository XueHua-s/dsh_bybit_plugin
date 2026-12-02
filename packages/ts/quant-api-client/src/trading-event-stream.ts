import type { components } from './generated/paper-paths.js'
import { containsCapability, resolveServiceCapability, TransportError } from './transport.js'
import type { ClientErrorCode } from './transport.js'
import { validateResponse } from './validation.js'

type TradingStatus = components['schemas']['TradingReadStatus']
type TradingEvent = components['schemas']['TradingEvent']
export type TradingStreamEvent =
  | { type: 'status'; cursor: string; data: TradingStatus }
  | { type: 'trade'; cursor: string; data: TradingEvent }

const MAX_FRAME = 4096
const MAX_STREAM_BYTES = 512 * 1024
const MAX_STREAM_MS = 42000
const cursorPattern = /^([0-9a-f]{32})\.([1-9][0-9]{0,15})$/u

export function validTradingCursor(value: string): boolean {
  if (value === '0') return true
  const match = cursorPattern.exec(value)
  return match !== null && Number.isSafeInteger(Number(match[2]))
}

export function tradingCursorAdvances(previous: string, next: string): boolean {
  if (next === '0' || !validTradingCursor(next)) return false
  if (previous === '0') return true
  const current = cursorPattern.exec(previous)
  const received = cursorPattern.exec(next)
  return current !== null && received !== null && current[1] === received[1] && Number(received[2]) > Number(current[2])
}

export function tradingReadError(status: number): ClientErrorCode {
  switch (status) {
    case 401:
      return 'authentication_required'
    case 403:
      return 'forbidden'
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

async function abortable<T>(operation: () => Promise<T>, signal: AbortSignal): Promise<T> {
  signal.throwIfAborted()
  let onAbort: (() => void) | undefined
  const stopped = new Promise<never>((_, reject) => {
    onAbort = () => reject(signal.reason)
    signal.addEventListener('abort', onAbort, { once: true })
  })
  try {
    return await Promise.race([operation(), stopped])
  } finally {
    if (onAbort) signal.removeEventListener('abort', onAbort)
  }
}

async function* readMessages(reader: ReadableStreamDefaultReader<Uint8Array>, signal: AbortSignal) {
  const decoder = new TextDecoder('utf-8', { fatal: true })
  let pending = ''
  let bytes = 0
  while (true) {
    const { value, done } = await abortable(() => reader.read(), signal)
    signal.throwIfAborted()
    if (done) break
    bytes += value.byteLength
    if (bytes > MAX_STREAM_BYTES) throw new TransportError('response_too_large')
    pending += decoder.decode(value, { stream: true })
    let boundary = /\r?\n\r?\n/u.exec(pending)
    while (boundary !== null) {
      signal.throwIfAborted()
      if (boundary.index > MAX_FRAME) throw new TransportError('response_too_large')
      const message = pending.slice(0, boundary.index)
      pending = pending.slice(boundary.index + boundary[0].length)
      if (message && !/^:[^\r\n]*$/u.test(message)) yield message
      boundary = /\r?\n\r?\n/u.exec(pending)
    }
    if (pending.length > MAX_FRAME) throw new TransportError('response_too_large')
  }
  if (pending || decoder.decode()) throw new TransportError('invalid_response')
}

export async function* openTradingEventStream(
  endpoint: URL,
  fetcher: typeof globalThis.fetch,
  resolveCapability: () => string | Promise<string>,
  signal: AbortSignal,
  scopeMatches: (value: TradingStatus) => boolean,
  after: string | undefined,
): AsyncGenerator<TradingStreamEvent> {
  const lifetime = new AbortController()
  const combined = AbortSignal.any([signal, lifetime.signal])
  const timer = setTimeout(() => lifetime.abort(new TransportError('timeout')), MAX_STREAM_MS)
  let reader: ReadableStreamDefaultReader<Uint8Array> | undefined
  const cancelReader = () => void reader?.cancel().catch(() => {})
  try {
    const capability = await abortable(() => resolveServiceCapability(resolveCapability), combined)
    const response = await abortable(async () => {
      const reply = await fetcher(
        new Request(endpoint, {
          headers: { accept: 'text/event-stream', authorization: 'Bearer ' + capability },
          signal: combined,
          redirect: 'manual',
          cache: 'no-store',
        }),
      )
      if (combined.aborted) void reply.body?.cancel().catch(() => {})
      return reply
    }, combined)
    reader = response.body?.getReader()
    if (combined.aborted) {
      cancelReader()
      combined.throwIfAborted()
    }
    combined.addEventListener('abort', cancelReader, { once: true })
    if (response.redirected || (response.status >= 300 && response.status < 400))
      throw new TransportError('redirect_rejected')
    if (response.status !== 200) throw new TransportError(tradingReadError(response.status))
    if (!reader || response.headers.get('content-type')?.split(';')[0]?.trim().toLowerCase() !== 'text/event-stream')
      throw new TransportError('invalid_response')
    let cursor = after
    let sawStatus = false
    for await (const message of readMessages(reader, combined)) {
      if (message === 'event: unavailable\ndata: {}') throw new TransportError('unavailable')
      const match = /^id: ([0-9a-f.]+)\r?\nevent: (status|trade)\r?\ndata: (\{[^\r\n]*\})$/u.exec(message)
      const received = match?.[1]
      if (!received || !match?.[3] || !validTradingCursor(received)) throw new TransportError('invalid_response')
      const data: unknown = JSON.parse(match[3])
      if (containsCapability(data, capability) || received.includes(capability))
        throw new TransportError('invalid_response')
      if (match[2] === 'status') {
        if (
          !validateResponse('TradingReadStatus', data) ||
          !scopeMatches(data) ||
          (cursor !== undefined && cursor !== received)
        )
          throw new TransportError('invalid_response')
        cursor = received
        sawStatus = true
        yield { type: 'status', cursor, data }
      } else {
        if (
          !sawStatus ||
          cursor === undefined ||
          !tradingCursorAdvances(cursor, received) ||
          !validateResponse('TradingEvent', data) ||
          data.cursor !== received
        )
          throw new TransportError('invalid_response')
        cursor = received
        yield { type: 'trade', cursor, data }
      }
    }
    if (!sawStatus) throw new TransportError('invalid_response')
  } catch (error: unknown) {
    if (combined.aborted && combined.reason instanceof TransportError) throw combined.reason
    if (error instanceof TransportError) throw error
    throw new TransportError(
      error instanceof SyntaxError || (error instanceof TypeError && reader) ? 'invalid_response' : 'network_error',
    )
  } finally {
    clearTimeout(timer)
    combined.removeEventListener('abort', cancelReader)
    cancelReader()
    reader?.releaseLock()
    lifetime.abort()
  }
}
