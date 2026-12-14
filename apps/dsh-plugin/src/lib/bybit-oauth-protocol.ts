import { createHash, randomBytes } from 'node:crypto'
import { createServer, type Server } from 'node:http'

const CLIENT_ID = 'ai-agent'
const ENDPOINTS = {
  testnet: { auth: 'https://testnet.bybit.com', api: 'https://api2-testnet.bybit.com' },
  live: { auth: 'https://www.bybit.com', api: 'https://api2.bybit.com' },
} as const
const BODY_LIMIT = 64 * 1024
export const BYBIT_OAUTH_TIMEOUT_MS = 5 * 60_000
const CALLBACK_HOST = '127.0.0.1'
const CALLBACK_PATH = '/callback'
const CALLBACK_PORT_START = 9876
export type OAuthEnvironment = keyof typeof ENDPOINTS
export type AiAccountSummary = { sub_member_id: string; nickname: string }
export type SelectedBybitAccount = { uid: string; apiKey: string; apiSecret: string }

export function bybitAccountId(value: unknown): string | null {
  if (typeof value === 'number' && Number.isSafeInteger(value)) value = String(value)
  return typeof value === 'string' && /^\d{1,24}$/u.test(value) ? value : null
}

function newBybitProof(): { state: string; verifier: string } {
  return { state: randomBytes(24).toString('base64url'), verifier: randomBytes(32).toString('base64url') }
}

function bybitAuthorizationUrl(env: OAuthEnvironment, redirectUri: string, state: string, verifier: string): string {
  const url = new URL('/oauth', ENDPOINTS[env].auth)
  url.search = new URLSearchParams({
    client_id: CLIENT_ID,
    response_type: 'code',
    scope: 'ai-account',
    state,
    redirect_uri: redirectUri,
    code_challenge: createHash('sha256').update(verifier).digest('base64url'),
    code_challenge_method: 'S256',
  }).toString()
  return url.toString()
}

async function bindCallback(server: Server, signal: AbortSignal): Promise<number> {
  for (let port = CALLBACK_PORT_START; port <= CALLBACK_PORT_START + 10; port += 1) {
    signal.throwIfAborted()
    const bound = await new Promise<boolean>((resolve, reject) => {
      const onError = (error: NodeJS.ErrnoException) => {
        server.off('listening', onListening)
        if (error.code === 'EADDRINUSE') resolve(false)
        else reject(new Error('Bybit OAuth callback is unavailable'))
      }
      const onListening = () => {
        server.off('error', onError)
        resolve(true)
      }
      server.once('error', onError)
      server.once('listening', onListening)
      server.listen(port, CALLBACK_HOST)
    })
    if (bound) return port
  }
  throw new Error('Bybit OAuth callback ports are unavailable')
}

/** Open one callback for a host-owned PKCE attempt. Proof and code stay off disk. */
export async function openBybitAuthorization(
  env: OAuthEnvironment,
  parent: AbortSignal,
  accept?: (proof: { code: string; state: string; verifier: string }) => Promise<void>,
) {
  const { state, verifier } = newBybitProof()
  const signal = AbortSignal.any([parent, AbortSignal.timeout(BYBIT_OAUTH_TIMEOUT_MS)])
  let port = 0
  let resolve!: (value: string) => void
  let reject!: (error: Error) => void
  const code = new Promise<string>((accept, refuse) => {
    resolve = accept
    reject = refuse
  })
  let claimed = false
  // A callback can end before the caller starts waiting for its result.
  void code.catch(() => undefined)
  const server = createServer({ requestTimeout: 6_000, headersTimeout: 5_000 }, async (request, response) => {
    let target: URL
    try {
      if (!request.url?.startsWith('/callback?') || request.url.length > 4096) throw new Error('Invalid callback')
      target = new URL(request.url, `http://${CALLBACK_HOST}:${port}`)
    } catch {
      response.writeHead(404).end()
      return
    }
    const reply = (status: number, body: string) => {
      response
        .writeHead(status, {
          'content-type': 'text/plain; charset=utf-8',
          'cache-control': 'no-store',
          'referrer-policy': 'no-referrer',
          connection: 'close',
        })
        .end(body)
    }
    if (
      request.method !== 'GET' ||
      request.headers.host !== `${CALLBACK_HOST}:${port}` ||
      signal.aborted ||
      claimed ||
      target.searchParams.getAll('state').length !== 1 ||
      target.searchParams.get('state') !== state
    ) {
      reply(403, 'Invalid authorization callback.')
      return
    }
    const value = target.searchParams.get('code')
    if (target.searchParams.has('error')) {
      claimed = true
      reply(403, 'Authorization was declined. Return to DeepSeek Harness.')
      finish()
      reject(new Error('Bybit OAuth authorization declined'))
      return
    }
    if (target.searchParams.getAll('code').length !== 1 || !bybitSecret(value, 2048)) {
      reply(400, 'Invalid authorization code.')
      return
    }
    claimed = true
    try {
      if (accept !== undefined) await accept({ code: value, state, verifier })
      signal.throwIfAborted()
    } catch {
      if (!response.destroyed) reply(500, 'Unable to finish authorization. Return to DeepSeek Harness.')
      finish()
      reject(new Error('Bybit OAuth callback could not be accepted'))
      return
    }
    reply(200, 'Authorization received. Return to DeepSeek Harness to select the account.')
    finish()
    resolve(value)
  })
  function finish(): void {
    signal.removeEventListener('abort', abort)
    server.close()
  }
  function abort(): void {
    finish()
    server.closeAllConnections()
    reject(new Error('Bybit OAuth callback cancelled'))
  }
  try {
    port = await bindCallback(server, signal)
    signal.throwIfAborted()
  } catch (error) {
    abort()
    throw error
  }
  signal.addEventListener('abort', abort, { once: true })
  return {
    url: bybitAuthorizationUrl(env, `http://${CALLBACK_HOST}:${port}${CALLBACK_PATH}`, state, verifier),
    port,
    state,
    verifier,
    code,
    close: abort,
  }
}

export function bybitSecret(value: unknown, limit = 1024): value is string {
  return typeof value === 'string' && value.length > 0 && value.length <= limit && /^[!-~]+$/u.test(value)
}

function object(value: unknown): Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : {}
}

async function payload(response: Response, signal: AbortSignal): Promise<Record<string, unknown>> {
  if (!response.ok || response.redirected || response.body === null) {
    void response.body?.cancel().catch(() => undefined)
    throw new Error('Rejected OAuth HTTP response')
  }
  const reader = response.body.getReader()
  const chunks: Uint8Array[] = []
  let size = 0
  try {
    while (true) {
      const chunk = await reader.read()
      signal.throwIfAborted()
      if (chunk.done) break
      size += chunk.value.byteLength
      if (size > BODY_LIMIT) throw new Error('OAuth response too large')
      chunks.push(chunk.value)
    }
    const document = object(JSON.parse(new TextDecoder('utf8', { fatal: true }).decode(Buffer.concat(chunks, size))))
    const code = document.retCode ?? document.ret_code ?? 0
    if (code !== 0) throw new Error('Rejected OAuth response')
    return document
  } catch (error) {
    void reader.cancel().catch(() => undefined)
    throw error
  } finally {
    reader.releaseLock()
  }
}

/** Fixed protocol operations only. Upstream and network messages may contain secrets. */
async function request(
  env: OAuthEnvironment,
  path: '/oauth/v1/public/access_token' | '/oauth/v1/public/refresh_token' | '/oauth/v1/resource/restrict/ai_accounts',
  options: { token?: string; query?: URLSearchParams; form?: Record<string, string>; signal?: AbortSignal | undefined },
): Promise<unknown> {
  const signal = AbortSignal.any([
    AbortSignal.timeout(15_000),
    ...(options.signal === undefined ? [] : [options.signal]),
  ])
  try {
    const url = new URL(path, ENDPOINTS[env].api)
    if (options.query !== undefined) url.search = options.query.toString()
    const headers: Record<string, string> = { accept: 'application/json' }
    if (options.token !== undefined) {
      if (!bybitSecret(options.token, 4096)) throw new Error('Invalid OAuth token')
      headers.authorization = `Bearer ${options.token}`
    }
    if (options.form !== undefined) headers['content-type'] = 'application/x-www-form-urlencoded'
    const response = await fetch(url.toString(), {
      ...(options.form === undefined
        ? { method: 'GET' }
        : { method: 'POST', body: new URLSearchParams({ client_id: CLIENT_ID, ...options.form }).toString() }),
      headers,
      signal,
      redirect: 'error',
      credentials: 'omit',
    })
    const document = await payload(response, signal)
    return document.result ?? document
  } catch {
    throw new Error(`Bybit ${env} OAuth failed`)
  }
}

export async function exchangeBybitCode(env: OAuthEnvironment, code: string, verifier: string, signal?: AbortSignal) {
  return object(
    await request(env, '/oauth/v1/public/access_token', { form: { code, code_verifier: verifier }, signal }),
  )
}

export async function refreshBybitToken(env: OAuthEnvironment, refreshToken: string) {
  return object(await request(env, '/oauth/v1/public/refresh_token', { form: { refresh_token: refreshToken } }))
}

function rows(result: unknown): unknown[] {
  const accounts = object(result).accounts
  return Array.isArray(result)
    ? result
    : Array.isArray(accounts)
      ? accounts
      : accounts === undefined
        ? [result]
        : [accounts]
}

export async function listBybitAccounts(
  env: OAuthEnvironment,
  token: string,
  signal?: AbortSignal,
): Promise<AiAccountSummary[]> {
  const result = await request(env, '/oauth/v1/resource/restrict/ai_accounts', { token, signal })
  const accounts = Array.isArray(result) ? result : object(result).accounts
  if (!Array.isArray(accounts) || accounts.length > 5) throw new Error('Invalid Bybit OAuth account list')
  const seen = new Set<string>()
  return accounts.map((record: unknown) => {
    const row = object(record)
    const id = bybitAccountId(row.sub_member_id)
    if (id === null || seen.has(id)) throw new Error('Invalid Bybit OAuth account identity')
    seen.add(id)
    const nickname =
      typeof row.nickname === 'string'
        ? row.nickname
            .replace(/[\p{Cc}\p{Cf}]/gu, '')
            .trim()
            .slice(0, 48)
        : ''
    return { sub_member_id: id, nickname: nickname || 'Bybit AI account' }
  })
}

export async function readBybitAccount(
  env: OAuthEnvironment,
  token: string,
  query: { uid: string } | { create: true },
  signal?: AbortSignal,
): Promise<SelectedBybitAccount> {
  const result = await request(env, '/oauth/v1/resource/restrict/ai_accounts', {
    token,
    query: new URLSearchParams('uid' in query ? { sub_member_id: query.uid } : { is_create: 'true' }),
    signal,
  })
  const matches = rows(result)
    .map(object)
    .filter((row) => {
      const id = bybitAccountId(row.sub_member_id)
      return 'uid' in query ? id === query.uid : id !== null
    })
  const account = matches[0]
  if (
    matches.length !== 1 ||
    account === undefined ||
    !bybitSecret(account.api_key) ||
    !bybitSecret(account.api_secret)
  ) {
    throw new Error('Bybit OAuth returned no matching selected account credential')
  }
  const uid = bybitAccountId(account.sub_member_id)
  if (uid === null) throw new Error('Invalid Bybit OAuth account identity')
  return { uid, apiKey: account.api_key, apiSecret: account.api_secret }
}
