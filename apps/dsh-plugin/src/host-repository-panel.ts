import type { HostRuntime } from './host-runtime.js'
import { dashboardOriginAllowed } from './lib/dashboard-origin.js'
import { readRepositoryReference, REFERENCE_INPUT } from './lib/repository-reference.js'
import { validToolArguments } from './lib/tool-arguments.js'
import {
  REPOSITORY_PANEL_PATH,
  REPOSITORY_READ_HEADER,
  type RepositoryPanelResponse,
} from './repository-panel-contract.js'

const BODY_LIMIT = 16_384
const { repository, revision, path } = REFERENCE_INPUT.properties
const input = {
  type: 'object',
  additionalProperties: false,
  required: ['repository'],
  properties: { repository, revision, path },
}
const json = (body: RepositoryPanelResponse, status = 200) =>
  Response.json(body, { status, headers: { 'cache-control': 'no-store' } })

async function readSelector(request: Request): Promise<Record<string, unknown> | null> {
  if (
    request.headers.get('content-type')?.split(';')[0]?.trim().toLowerCase() !== 'application/json' ||
    Number(request.headers.get('content-length')) > BODY_LIMIT ||
    request.body === null
  )
    return null
  const reader = request.body.getReader()
  const signal = AbortSignal.any([request.signal, AbortSignal.timeout(5_000)])
  const cancel = () => void reader.cancel().catch(() => undefined)
  signal.addEventListener('abort', cancel, { once: true })
  const chunks: Uint8Array[] = []
  let size = 0
  try {
    signal.throwIfAborted()
    while (true) {
      const chunk = await reader.read()
      signal.throwIfAborted()
      if (chunk.done) break
      size += chunk.value.byteLength
      if (size > BODY_LIMIT) return null
      chunks.push(chunk.value)
    }
    const parsed: unknown = JSON.parse(new TextDecoder('utf8', { fatal: true }).decode(Buffer.concat(chunks, size)))
    return validToolArguments(input, parsed) ? (parsed as Record<string, unknown>) : null
  } catch {
    return null
  } finally {
    signal.removeEventListener('abort', cancel)
    cancel()
    reader.releaseLock()
  }
}

/** Explicit authenticated user read; no Agent, credential, account or execution service is involved. */
export function registerRepositoryPanel({ ctx, settings }: Pick<HostRuntime, 'ctx' | 'settings'>): void {
  ctx.inject(['webServer', 'connection'], (web) => {
    web.effect(() => {
      const lifetime = new AbortController()
      let reading = false
      const unmount = web.connection.fetch.register({
        path: REPOSITORY_PANEL_PATH,
        methods: ['POST'],
        requestBody: 'buffered',
        async fetch(request) {
          const target = new URL(request.url)
          if (
            request.method !== 'POST' ||
            target.search !== '' ||
            request.headers.get(REPOSITORY_READ_HEADER) !== '1' ||
            !dashboardOriginAllowed(request, target)
          )
            return json({ ok: false, code: 'forbidden' }, 403)
          if (settings.env !== 'testnet') return json({ ok: false, code: 'disabled' }, 403)
          if (!settings.aiEnabled) return json({ ok: false, code: 'ai_disabled' }, 403)
          if (lifetime.signal.aborted || request.signal.aborted) return json({ ok: false, code: 'unavailable' }, 503)
          const args = await readSelector(request)
          if (args === null) return json({ ok: false, code: 'invalid_arguments' }, 422)
          if (reading) return json({ ok: false, code: 'busy' }, 409)
          reading = true
          try {
            const signal = AbortSignal.any([request.signal, lifetime.signal])
            const receipt = await readRepositoryReference(args, signal)
            return signal.aborted
              ? json({ ok: false, code: 'unavailable' }, 503)
              : json({ ok: true, environment: 'testnet', receipt })
          } catch {
            return json({ ok: false, code: 'unavailable' }, 503)
          } finally {
            reading = false
          }
        },
      })
      return async () => {
        lifetime.abort()
        await unmount?.()
      }
    }, 'bybit-quant: explicit repository evidence read')
  })
}
