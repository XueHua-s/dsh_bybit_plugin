import assert from 'node:assert/strict'
import { rmSync } from 'node:fs'
import { join } from 'node:path'
import { mock } from 'node:test'
import { apply } from '../dist/index.js'
import { BybitClient, MARKET_ENDPOINTS } from '../dist/lib/bybit.js'
import { BybitReadRateLimit } from '../dist/lib/bybit-error.js'
import type { ToolDefinition } from '../src/host-runtime.js'
import { ctx, directory, disposers, routes, stateFile, tools } from './integration-host-fixture.ts'
import { matchesOutputSchema } from './tool-output-schema.ts'

const originalFetch = globalThis.fetch
const existingHome = process.env.DSH_HOME
const clock = { wall: Date.parse('2026-11-29T15:00:00Z'), elapsed: 1_000.25 }
const wallTime = mock.method(Date, 'now', () => clock.wall)
const elapsedTime = mock.method(performance, 'now', () => clock.elapsed)
const connection = 'bybit_test_connection'
const account = 'bybit_get_account'
const fixtureKey = 'fixture-limited-account'
let key = fixtureKey
let respond: () => Response | Promise<Response>
let mockError: unknown
const requests: Array<{ origin: string; path: string; key: string | null }> = []
const marketTime = { timeSecond: '1795964400', timeNano: '1795964400000000000' }
const wallet = { list: [{ accountType: 'UNIFIED', coin: [] }] }
const envelope = (result: unknown) => Response.json({ retCode: 0, result })
const limited = (retryAfterMs: number, retCode: number | null = null) => ({
  ok: false,
  code: 'rate_limited',
  retCode,
  retryAfterMs,
})
const cooldown = (retryAfterMs: number) => ({ ok: false, code: 'cooldown', retCode: null, retryAfterMs })

globalThis.fetch = async (input, init) => {
  try {
    const url = new URL(input instanceof Request ? input.url : input)
    assert.ok(url.origin === MARKET_ENDPOINTS.testnet || url.origin === MARKET_ENDPOINTS.demo)
    assert.equal(init?.method, 'GET')
    assert.equal(init?.redirect, 'error')
    requests.push({ origin: url.origin, path: url.pathname, key: new Headers(init?.headers).get('X-BAPI-API-KEY') })
    return await respond()
  } catch (error) {
    mockError = error
    throw error
  }
}

async function call(name: string, args: Record<string, unknown> = {}, signal?: AbortSignal) {
  const tool: ToolDefinition | undefined = tools.get(name)
  assert.ok(tool)
  const result = await tool.execute(args, signal === undefined ? {} : { signal })
  assert.equal(mockError, undefined)
  assert.ok(matchesOutputSchema(tool.output.schema, result), `${name} returned an invalid response`)
  return result as Record<string, unknown>
}

async function testOriginCooldown() {
  let discarded = false
  const body = new ReadableStream({
    cancel() {
      discarded = true
    },
  })
  respond = () => new Response(body, { status: 429, headers: { 'Retry-After': '2' } })
  assert.deepEqual(await call(connection), limited(2_000))
  assert.ok(discarded, 'HTTP 429 does not wait for a response body')
  assert.deepEqual(await call(account), cooldown(2_000))
  assert.deepEqual(await call(account, {}, AbortSignal.abort()), { ok: false, code: 'cancelled', retCode: null })
  assert.equal(requests.length, 1, 'separate market and account clients share the origin limit')

  const panel: (request: Request) => Response | Promise<Response> = routes.get('/api/bybit-quant').fetch
  const healthResponse = await panel(new Request('http://localhost/api/bybit-quant?view=health'))
  const health = (await healthResponse.json()) as { runtime: Record<string, unknown> }
  assert.deepEqual(health.runtime.bybitReadLimits, { rateLimited: 1, cooldownSuppressed: 1 })
  assert.equal(health.runtime.requests, 0, 'the signed suppression is not an outbound request')

  const demo = new BybitClient({ env: 'demo', marketEndpoint: MARKET_ENDPOINTS.demo })
  respond = () => envelope(marketTime)
  assert.deepEqual(await demo.publicRequest('/v5/market/time', {}), marketTime)
  assert.equal(requests.at(-1)?.origin, MARKET_ENDPOINTS.demo)

  clock.elapsed += 1_999.75
  assert.deepEqual(await call(account), cooldown(1))
  clock.elapsed += 0.25
  respond = () => envelope(wallet)
  assert.equal((await call(account)).ok, true)
  assert.deepEqual(requests.at(-1), {
    origin: MARKET_ENDPOINTS.testnet,
    path: '/v5/account/wallet-balance',
    key: fixtureKey,
  })
}

async function testSignedRouteCooldown() {
  let finish: ((response: Response) => void) | undefined
  const delayed = new Promise<Response>((resolve) => {
    finish = resolve
  })
  const started = new Promise<void>((resolve) => {
    respond = () => {
      resolve()
      return delayed
    }
  })
  const legacyBalance = call('bybit_account', { view: 'balance' })
  await started
  const sent = requests.length
  key = 'fixture-rotated-account'
  respond = () => envelope(wallet)
  assert.equal((await call(account)).ok, true)
  assert.ok(finish)
  finish(
    Response.json(
      { retCode: 10006, retMsg: 'untrusted upstream text' },
      { headers: { 'Retry-After': '1', 'X-Bapi-Limit-Reset-Timestamp': String(clock.wall + 5_000) } },
    ),
  )
  assert.deepEqual(await legacyBalance, limited(5_000, 10006))
  assert.equal(requests.length, sent + 1, 'the balance fallback stops at the upstream limit')
  assert.equal((await call(account)).ok, true)

  key = fixtureKey
  clock.wall += 3_600_000
  assert.deepEqual(await call(account, { coin: 'USDT' }), cooldown(5_000))
  assert.equal(requests.length, sent + 2, 'the route and credential, without its query, are cooling down')

  respond = () => envelope({ marginMode: 'REGULAR_MARGIN', unifiedMarginStatus: 1 })
  assert.equal((await call(connection, { scope: 'signed' })).ok, true)
  assert.equal(requests.at(-1)?.path, '/v5/account/info')
  clock.elapsed += 5_000
  respond = () => envelope(wallet)
  assert.equal((await call(account)).ok, true)
}

async function testForbiddenResponse() {
  respond = () => Response.json({ retCode: 10005 }, { status: 403 })
  assert.deepEqual(await call(account), { ok: false, code: 'exchange_error', retCode: 10005 })
  let discarded = false
  const encoder = new TextEncoder()
  const splitBody = new ReadableStream({
    start(controller) {
      for (const chunk of ['<html>Access too ', 'frequent</html>', 'untrusted trailing content']) {
        controller.enqueue(encoder.encode(chunk))
      }
    },
    cancel() {
      discarded = true
    },
  })
  respond = () => new Response(splitBody, { status: 403, headers: { 'Retry-After': '1' } })
  assert.deepEqual(await call(connection), limited(600_000))
  assert.ok(discarded, 'the transport stops reading upon detecting a frequency ban')
  clock.elapsed += 599_999
  assert.deepEqual(await call(account), cooldown(1))
  clock.elapsed += 1
  respond = () => envelope(marketTime)
  assert.equal((await call(connection)).ok, true)
}

async function testJsonFrequencyLimit() {
  const seen: boolean[] = []
  const client = new BybitClient({
    marketEndpoint: MARKET_ENDPOINTS.testnet,
    observeRequest: ({ ok }) => seen.push(ok),
  })
  const read = () => client.publicRequest('/v5/market/time', {})
  respond = () =>
    Response.json({ retCode: 429 }, { headers: { 'Retry-After': new Date(clock.wall + 4_000).toUTCString() } })
  await assert.rejects(read, { name: 'BybitReadRateLimit', retCode: 429, retryAfterMs: 4_000 })
  const { rateLimitedReads, cooldownSuppressedReads, ...httpMetrics } = client.metrics
  assert.equal(rateLimitedReads, 1)
  assert.equal(cooldownSuppressedReads, 0)
  respond = () => assert.fail('a local cooldown issued an outbound request')
  await assert.rejects(read, (error) => error instanceof BybitReadRateLimit && error.outcome === 'cooldown')
  assert.deepEqual(client.metrics, { ...httpMetrics, rateLimitedReads: 1, cooldownSuppressedReads: 1 })
  assert.deepEqual(seen, [false])
  clock.elapsed += 4_000
  respond = () => envelope(marketTime)
  assert.deepEqual(await read(), marketTime)
  assert.deepEqual(seen, [false, true])
  assert.equal(mockError, undefined)
}

try {
  process.env.DSH_HOME = directory
  apply(
    {
      ...ctx,
      credentials: {
        async resolve(name: string) {
          return { value: name === 'BQ_LIMIT_FIXTURE_KEY' ? key : 'fixture-signing-secret' }
        },
      },
    },
    {
      env: 'testnet',
      stateFile,
      credentialsFile: join(directory, 'unconfigured.json'),
      apiKeyEnv: 'BQ_LIMIT_FIXTURE_KEY',
      apiSecretEnv: 'BQ_LIMIT_FIXTURE_SECRET',
    },
  )
  await testOriginCooldown()
  await testSignedRouteCooldown()
  await testForbiddenResponse()
  await testJsonFrequencyLimit()
  console.log('Bybit read limit, cooldown, metrics and recovery: ok')
} finally {
  for (const dispose of disposers.toReversed()) await dispose()
  globalThis.fetch = originalFetch
  wallTime.mock.restore()
  elapsedTime.mock.restore()
  if (existingHome === undefined) delete process.env.DSH_HOME
  else process.env.DSH_HOME = existingHome
  rmSync(directory, { recursive: true, force: true })
}
