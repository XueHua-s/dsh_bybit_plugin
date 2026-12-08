import { randomBytes, randomUUID } from 'node:crypto'
import { validateDshApiValue } from '@bybit-quant/quant-api-client'
import {
  BYBIT_CONNECT_PATH,
  BYBIT_OAUTH_ACTION_HEADER,
  BYBIT_OAUTH_ACTION_PATH,
  BYBIT_OAUTH_PANEL_PATH,
  BYBIT_OWNER_LINK_CODE,
} from './bybit-oauth-panel-contract.js'
import type { BybitAuthorizationAction, BybitAuthorizationStep } from './bybit-oauth-panel-contract.js'
import type { HostRuntime } from './host-runtime.js'
import { dashboardOriginAllowed } from './lib/dashboard-origin.js'
import {
  bybitAuthorizationKey,
  readManagedBybitAccount,
  registerBybitAuthorization,
  type BybitAuthorizationService,
} from './lib/bybit-managed-authorization.js'
import { BYBIT_OAUTH_TIMEOUT_MS } from './lib/bybit-oauth-protocol.js'
import type { OAuthEnvironment } from './lib/bybit-oauth-protocol.js'
import { linkNativeTestnetOwner } from './lib/bybit-owner-handoff.js'

const ATTEMPT_ID = /^[a-zA-Z0-9_-]{32}$/u
const BODY_LIMIT = 1024
const MAX_REMEMBERED_ATTEMPTS = 32

type Attempt = {
  id: string
  controller: AbortController
  step: BybitAuthorizationStep
  running: boolean
  retainUntil: number
  selected?: string
  select?: ((id: string) => void) | undefined
}

const json = (body: object, status = 200) => Response.json(body, { status, headers: { 'cache-control': 'no-store' } })
function reply(attempt: Attempt): Response {
  const body = { attempt: attempt.id, ...attempt.step }
  return validateDshApiValue('DshOAuthAttempt', body) ? json(body) : json({ code: 'unavailable' }, 503)
}

async function parseAction(request: Request, legacy: boolean): Promise<BybitAuthorizationAction | null> {
  if (
    request.headers.get('content-type')?.split(';')[0]?.trim().toLowerCase() !== 'application/json' ||
    Number(request.headers.get('content-length')) > BODY_LIMIT ||
    request.body === null
  ) {
    return null
  }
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
    if (validateDshApiValue('DshConnectAction', parsed)) return parsed
    if (!legacy) return null
    if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) return null
    const value = parsed as Record<string, unknown>
    const fields = Object.keys(value).sort().join(',')
    if (value.action === 'begin' && fields === 'action') return { action: 'begin', requestId: randomUUID() }
    if (
      value.action === 'link_owner' &&
      fields === 'action,code' &&
      typeof value.code === 'string' &&
      BYBIT_OWNER_LINK_CODE.test(value.code)
    ) {
      return { action: 'link_owner', code: value.code }
    }
    return null
  } catch {
    return null
  } finally {
    signal.removeEventListener('abort', cancel)
    cancel()
    reader.releaseLock()
  }
}

function beginAttempt(service: BybitAuthorizationService, env: OAuthEnvironment): Attempt {
  const attempt: Attempt = {
    id: randomBytes(24).toString('base64url'),
    controller: new AbortController(),
    step: { stage: 'waiting' },
    running: true,
    retainUntil: Date.now() + BYBIT_OAUTH_TIMEOUT_MS * 2,
  }
  const timeout = setTimeout(() => attempt.controller.abort(), BYBIT_OAUTH_TIMEOUT_MS)
  timeout.unref()
  const signal = attempt.controller.signal
  void Promise.resolve()
    .then(() =>
      service.begin({
        key: bybitAuthorizationKey(env),
        method: 'oauth',
        signal,
        interaction: {
          notify(notice) {
            if (!signal.aborted && notice.url !== undefined) attempt.step = { stage: 'open_browser', url: notice.url }
          },
          prompt(prompt) {
            signal.throwIfAborted()
            return new Promise<string>((resolve, reject) => {
              const abort = () => {
                attempt.select = undefined
                reject(new Error('Bybit OAuth attempt cancelled'))
              }
              signal.addEventListener('abort', abort, { once: true })
              attempt.select = (id) => {
                signal.removeEventListener('abort', abort)
                attempt.select = undefined
                attempt.step = { stage: 'authorizing' }
                resolve(id)
              }
              attempt.step = { stage: 'select_account', accounts: [...prompt.options] }
            })
          },
        },
      }),
    )
    .then(({ status }) => {
      attempt.step = { stage: status }
    })
    .catch(() => {
      attempt.step = { stage: signal.aborted ? 'cancelled' : 'failed' }
    })
    .finally(() => {
      clearTimeout(timeout)
      attempt.running = false
    })
  return attempt
}

export function registerBybitOAuthPanel({ ctx, settings }: HostRuntime): void {
  const env = settings.env
  if (env === 'demo' || typeof ctx.credentials?.readRecord !== 'function') return
  ctx.inject(['authorization'], (host) => {
    const service = host.authorization
    if (service !== undefined) {
      host.effect(() => registerBybitAuthorization(service, env), 'bybit-quant: register OAuth flow')
    }
  })
  ctx.inject(['webServer', 'connection', 'authorization'], (web) => {
    const service = web.authorization
    if (service === undefined) return
    let active: Attempt | undefined
    let linking = false
    const attempts = new Map<string, Attempt>()
    function retained(id: string | null): Attempt | undefined {
      if (id === null) return undefined
      const now = Date.now()
      for (const [requestId, attempt] of attempts) {
        if (!attempt.running && attempt.retainUntil <= now) attempts.delete(requestId)
        else if (attempt.id === id) return attempt
      }
      return undefined
    }
    web.effect(
      () =>
        web.connection.fetch.register({
          path: BYBIT_OAUTH_PANEL_PATH,
          methods: ['GET'],
          requestBody: 'buffered',
          async fetch(request) {
            const url = new URL(request.url)
            if (url.search === '') {
              try {
                const account = await readManagedBybitAccount(ctx.credentials, env)
                return json(
                  account !== undefined && env === 'testnet'
                    ? { connected: true, accountId: account.uid }
                    : { connected: account !== undefined },
                )
              } catch {
                return json({ code: 'unavailable' }, 503)
              }
            }
            const id = url.searchParams.get('attempt')
            const attempt = id !== null && ATTEMPT_ID.test(id) ? retained(id) : undefined
            return attempt !== undefined && url.searchParams.size === 1
              ? reply(attempt)
              : json({ code: 'not_found' }, 404)
          },
        }),
      'bybit-quant: OAuth status',
    )
    web.effect(() => {
      const lifetime = new AbortController()
      const unmount = [BYBIT_OAUTH_ACTION_PATH, BYBIT_CONNECT_PATH].map((path) =>
        web.connection.fetch.register({
          path,
          methods: ['POST'],
          requestBody: 'streaming',
          async fetch(request) {
            const url = new URL(request.url)
            if (
              request.method !== 'POST' ||
              url.search !== '' ||
              request.headers.get(BYBIT_OAUTH_ACTION_HEADER) !== '1' ||
              !dashboardOriginAllowed(request, url)
            ) {
              return json({ code: 'forbidden' }, 403)
            }
            const action = await parseAction(request, path === BYBIT_OAUTH_ACTION_PATH)
            if (action === null) return json({ code: 'invalid_arguments' }, 422)
            if (lifetime.signal.aborted) return json({ code: 'unavailable' }, 503)
            if (action.action === 'begin') {
              const now = Date.now()
              for (const [id, attempt] of attempts) {
                if (!attempt.running && attempt.retainUntil <= now) attempts.delete(id)
              }
              const prior = attempts.get(action.requestId)
              if (prior !== undefined) return reply(prior)
              if (linking || active?.running === true) return json({ code: 'busy' }, 409)
              if (attempts.size >= MAX_REMEMBERED_ATTEMPTS) return json({ code: 'busy' }, 409)
              active = beginAttempt(service, env)
              attempts.set(action.requestId, active)
              return reply(active)
            }
            if (action.action === 'link_owner') {
              if (env !== 'testnet') return json({ code: 'forbidden' }, 403)
              if (linking || active?.running === true) return json({ code: 'busy' }, 409)
              linking = true
              try {
                const account = await readManagedBybitAccount(ctx.credentials, env)
                if (account === undefined) return json({ code: 'not_found' }, 404)
                await linkNativeTestnetOwner(action.code, account, AbortSignal.any([request.signal, lifetime.signal]))
                return json({ linked: true })
              } catch {
                return json({ code: 'native_oauth_handoff_unavailable' }, 409)
              } finally {
                linking = false
              }
            }
            const attempt = retained(action.attempt)
            if (attempt === undefined) return json({ code: 'not_found' }, 404)
            if (action.action === 'cancel') {
              if (attempt.running && !attempt.controller.signal.aborted) {
                attempt.step = { stage: 'cancelling' }
                attempt.controller.abort()
              }
              return reply(attempt)
            }
            if (attempt.selected !== undefined) {
              return attempt.selected === action.id ? reply(attempt) : json({ code: 'request_conflict' }, 409)
            }
            if (
              attempt.step.stage !== 'select_account' ||
              !attempt.step.accounts.some((account) => account.id === action.id) ||
              attempt.select === undefined
            ) {
              return json({ code: 'invalid_arguments' }, 422)
            }
            attempt.selected = action.id
            attempt.select(action.id)
            return reply(attempt)
          },
        }),
      )
      return async () => {
        lifetime.abort()
        active?.controller.abort()
        attempts.clear()
        await Promise.all(unmount.map(async (dispose) => dispose?.()))
      }
    }, 'bybit-quant: OAuth authorization')
  })
}
