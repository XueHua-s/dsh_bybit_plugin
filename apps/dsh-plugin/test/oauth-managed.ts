import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { request } from 'node:http'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { apply } from '../dist/index.js'
import {
  BYBIT_CONNECT_PATH,
  BYBIT_OAUTH_ACTION_HEADER,
  BYBIT_OAUTH_ACTION_PATH,
  BYBIT_OAUTH_PANEL_PATH,
} from '../src/bybit-oauth-panel-contract.ts'
import type { BybitAuthorizationAttempt } from '../src/bybit-oauth-panel-contract.ts'
import type { PluginContext } from '../src/host-runtime.ts'
import type { BybitAuthorizationService } from '../src/lib/bybit-managed-authorization.ts'

type Flow = Parameters<BybitAuthorizationService['registerFlow']>[0]
const root = mkdtempSync(join(tmpdir(), 'bq-oauth-managed-'))
const source = join(root, 'existing.json')
const legacy = '{"env":"testnet","apiKey":"legacy-key-fixture","apiSecret":"legacy-pair-fixture"}\n'
writeFileSync(source, legacy, { mode: 0o600 })
const priorFetch = globalThis.fetch
const flows = new Map<string, Flow>()
const records = new Map<string, unknown>()
const routes = new Map<string, (req: Request) => Response | Promise<Response>>()
const disposers: Array<() => void | Promise<void>> = []
const outbound: string[] = []
let signedChecks = 0
const oauthKey = 'bybit-quant/bybit-testnet'

const authorization: BybitAuthorizationService = {
  registerFlow(flow) {
    assert.equal(flow.key, oauthKey)
    assert.equal(flows.has(flow.key), false)
    flows.set(flow.key, flow)
    return () => {
      flows.delete(flow.key)
    }
  },
  async begin({ key, method, interaction, signal }) {
    try {
      const flow = flows.get(key)
      assert.ok(flow)
      await flow.run({
        ...interaction,
        method,
        signal,
        async commit(record) {
          signal.throwIfAborted()
          records.set(key, record)
        },
      })
      return { status: 'authorized' }
    } catch (error) {
      if (signal.aborted) return { status: 'cancelled' }
      throw error
    }
  },
}

const effect: PluginContext['effect'] = (mount) => {
  const dispose = mount()
  if (dispose !== undefined) disposers.push(dispose)
}

const ctx: PluginContext = {
  credentials: {
    async resolve() {
      return undefined
    },
    async readRecord(key) {
      return records.get(key)
    },
  },
  systemPrompt: { section() {} },
  tools: { register() {} },
  effect,
  inject(_services, receive) {
    receive({
      authorization,
      effect,
      connection: {
        fetch: {
          register(route) {
            if (route.path === BYBIT_OAUTH_PANEL_PATH) {
              assert.deepEqual(route.methods, ['GET'])
              assert.equal(route.requestBody, 'buffered')
            }
            if (route.path === BYBIT_OAUTH_ACTION_PATH || route.path === BYBIT_CONNECT_PATH) {
              assert.deepEqual(route.methods, ['POST'])
              assert.equal(route.requestBody, 'streaming')
            }
            routes.set(route.path, route.fetch)
            return () => {
              routes.delete(route.path)
            }
          },
        },
      },
    })
  },
}

function mount(): void {
  apply(ctx, {
    env: 'testnet',
    credentialsFile: source,
    stateFile: join(root, 'state.json'),
    apiKeyEnv: 'BQ_MANAGED_FIXTURE_KEY',
    apiSecretEnv: 'BQ_MANAGED_FIXTURE_SECRET',
  })
}

async function unmount(): Promise<void> {
  for (const dispose of disposers.splice(0).reverse()) await dispose()
}

function panel(
  query = '',
  body?: unknown,
  origin: string | null = 'http://127.0.0.1:8769',
  marked = true,
  canonical = false,
) {
  const path = body === undefined ? BYBIT_OAUTH_PANEL_PATH : canonical ? BYBIT_CONNECT_PATH : BYBIT_OAUTH_ACTION_PATH
  const handler = routes.get(path)
  assert.ok(handler)
  const target = `${origin === null ? 'http://dsh.internal' : 'http://127.0.0.1:8769'}${path}${query}`
  return handler(
    new Request(
      target,
      body === undefined
        ? undefined
        : {
            method: 'POST',
            body: JSON.stringify(body),
            headers: {
              ...(origin === null ? { host: '127.0.0.1:8769' } : { origin }),
              'content-type': 'application/json',
              ...(marked ? { [BYBIT_OAUTH_ACTION_HEADER]: '1' } : {}),
            },
          },
    ),
  )
}

async function waitFor(attempt: string, stage: BybitAuthorizationAttempt['stage']): Promise<BybitAuthorizationAttempt> {
  for (let iteration = 0; iteration < 100; iteration++) {
    const response = await panel(`?attempt=${attempt}`)
    assert.equal(response.status, 200)
    const progress = (await response.json()) as BybitAuthorizationAttempt
    if (progress.stage === stage) return progress
    assert.notEqual(progress.stage, 'failed')
    await delay(10)
  }
  throw new Error(`Missing OAuth panel stage ${stage}`)
}

async function callback(attempt: BybitAuthorizationAttempt, state: string | null): Promise<number> {
  assert.ok(attempt.stage === 'open_browser' || attempt.stage === 'enter_token')
  const consent = new URL(attempt.url)
  assert.equal(consent.origin, 'https://testnet.bybit.com')
  assert.equal(consent.searchParams.get('code_challenge_method'), 'S256')
  const redirect = new URL(consent.searchParams.get('redirect_uri') ?? '')
  redirect.searchParams.set('state', state ?? consent.searchParams.get('state') ?? '')
  redirect.searchParams.set('code', 'managed-code-fixture')
  return new Promise((resolve, reject) => {
    const local = request(redirect, (response) => {
      response.resume()
      response.on('end', () => resolve(response.statusCode ?? 0))
    })
    local.on('error', reject)
    local.end()
  })
}

const envelope = (result: unknown) => Response.json({ retCode: 0, result })
let detachAfterKeyRead = false
let ipResponse: unknown = ['*']
let keyPermissions: Record<string, unknown> = { ContractTrade: ['Order', 'Position'], Wallet: ['AccountTransfer'] }
let availableBalance = '0'
let bearer = 'Bearer managed-access-fixture'
let accountLookupDenied = false
let expectedChallenge: string | null = null
let rejectCode = false
globalThis.fetch = async (input, init) => {
  const url = new URL(String(input))
  if (url.origin === 'https://api-testnet.bybit.com') {
    assert.equal(init?.method, 'GET')
    assert.equal(new Headers(init?.headers).get('x-bapi-api-key'), 'oauth-pair-fixture-key')
    signedChecks += 1
    if (url.pathname === '/v5/user/query-api') {
      if (detachAfterKeyRead) records.delete(oauthKey)
      return envelope({
        readOnly: 0,
        permissions: keyPermissions,
        ips: ipResponse,
        userID: 42,
        apiKey: 'response-key-fixture',
        secret: 'response-secret-fixture',
        note: 'upstream-note-fixture',
      })
    }
    assert.equal(url.pathname, '/v5/account/wallet-balance')
    assert.equal(url.searchParams.get('accountType'), 'UNIFIED')
    assert.equal(url.searchParams.get('coin'), 'USDT')
    return envelope({ list: [{ accountType: 'UNIFIED', totalAvailableBalance: availableBalance }] })
  }
  assert.equal(url.origin, 'https://api2-testnet.bybit.com')
  assert.equal(init?.redirect, 'error')
  outbound.push(url.pathname + url.search)
  if (url.pathname.endsWith('/access_token')) {
    assert.equal(init?.method, 'POST')
    const body = new URLSearchParams(String(init?.body))
    assert.equal(body.get('client_id'), 'ai-agent')
    assert.equal(body.get('code'), expectedChallenge ? 'manual-code-fixture' : 'managed-code-fixture')
    assert.ok(body.get('code_verifier'))
    assert.equal(new Headers(init?.headers).has('authorization'), false)
    if (expectedChallenge) {
      assert.equal(
        createHash('sha256')
          .update(body.get('code_verifier') ?? '')
          .digest('base64url'),
        expectedChallenge,
      )
    }
    if (rejectCode) return Response.json({ ret_code: 50000, ret_msg: 'upstream-private-fixture' })
    return envelope({ access_token: 'managed-access-fixture' })
  }
  assert.equal(new Headers(init?.headers).get('authorization'), bearer)
  assert.equal(init?.method, 'GET')
  assert.equal(url.pathname, '/oauth/v1/resource/restrict/ai_accounts')
  if (!url.search) {
    if (accountLookupDenied) return Response.json({ retCode: 33004, retMsg: bearer })
    return envelope({ accounts: [{ sub_member_id: '42', nickname: bearer, api_secret: 'discarded-fixture' }] })
  }
  assert.equal(url.searchParams.get('sub_member_id'), '42')
  assert.equal(url.searchParams.has('is_create'), false)
  return envelope({ sub_member_id: '42', api_key: 'oauth-pair-fixture-key', api_secret: 'oauth-pair-fixture-secret' })
}

try {
  mount()
  assert.deepEqual(await (await panel()).json(), { connected: false })
  assert.equal((await panel('', { action: 'begin' }, 'https://foreign.invalid')).status, 403)
  assert.equal((await panel('', { action: 'begin' }, undefined, false)).status, 403)
  assert.equal((await panel('', { action: 'begin', data: 'z'.repeat(2048) })).status, 422)
  assert.equal((await panel('', { action: 'begin' }, undefined, true, true)).status, 422)
  const action = { action: 'begin', requestId: '6dfdb70c-8411-4145-9d9a-cb739d72ed85' }
  const attempt = (await (await panel('', action, undefined, true, true)).json()) as BybitAuthorizationAttempt
  const retry = (await (await panel('', action, undefined, true, true)).json()) as BybitAuthorizationAttempt
  assert.equal(retry.attempt, attempt.attempt)
  assert.equal((await panel('', { action: 'begin' })).status, 409)
  assert.equal((await panel('?attempt=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa')).status, 404)
  const browser = await waitFor(attempt.attempt, 'enter_token')
  assert.equal(await callback(browser, 'wrong-state'), 403)
  assert.equal(records.size, 0)
  assert.equal(await callback(browser, null), 200)
  const picking = await waitFor(attempt.attempt, 'select_account')
  assert.equal(picking.stage, 'select_account')
  assert.deepEqual(picking.accounts, [{ id: '42', label: 'UID 42' }])
  const tooLate = { action: 'submit_token', attempt: attempt.attempt, token: 'unused-fixture' }
  assert.equal((await panel('', tooLate, undefined, true, true)).status, 422)
  assert.equal((await panel('', { action: 'select', attempt: attempt.attempt, id: '43' })).status, 422)
  assert.equal(records.size, 0)
  const choose = { action: 'select', attempt: attempt.attempt, id: '42' }
  await panel('', choose, undefined, true, true)
  const success = await waitFor(attempt.attempt, 'authorized')
  assert.deepEqual(success, { attempt: attempt.attempt, stage: 'authorized' })
  assert.deepEqual(await (await panel('', choose, undefined, true, true)).json(), success)
  assert.equal((await panel('', { ...choose, id: '43' }, undefined, true, true)).status, 409)
  assert.deepEqual(await (await panel()).json(), { connected: true, accountId: '42' })
  assert.deepEqual(outbound, [
    '/oauth/v1/public/access_token',
    '/oauth/v1/resource/restrict/ai_accounts',
    '/oauth/v1/resource/restrict/ai_accounts?sub_member_id=42',
  ])
  assert.equal(readFileSync(source, 'utf8'), legacy)

  for (const refused of [false, true]) {
    const grant = records.get(oauthKey)
    const link = (await (await panel('', { action: 'begin' })).json()) as BybitAuthorizationAttempt
    const input = await waitFor(link.attempt, 'enter_token')
    assert.ok(input.stage === 'enter_token')
    expectedChallenge = new URL(input.url).searchParams.get('code_challenge')
    assert.ok(expectedChallenge)
    rejectCode = refused
    const answer = { action: 'submit_code', attempt: link.attempt, code: 'manual-code-fixture' }
    const sent = outbound.length
    assert.equal((await panel('', answer, 'https://foreign.invalid', true, true)).status, 403)
    assert.equal((await panel('', answer, null, false, true)).status, 403)
    assert.equal((await panel('', answer)).status, 403)
    for (const code of ['', 'bad\ncode', 'x'.repeat(2049)]) {
      assert.equal((await panel('', { ...answer, code }, null, true, true)).status, 422)
    }
    assert.equal((await panel('', { ...answer, token: 'unexpected' }, null, true, true)).status, 422)
    assert.equal((await panel('', { ...answer, attempt: attempt.attempt }, null, true, true)).status, 422)
    assert.equal(outbound.length, sent)
    assert.equal((await panel('', answer, null, true, true)).status, 200)
    assert.equal((await panel('', answer, null, true, true)).status, 422)
    if (refused) {
      assert.deepEqual(await waitFor(link.attempt, 'failed'), {
        attempt: link.attempt,
        stage: 'failed',
        reason: 'code_exchange',
      })
      assert.deepEqual(outbound.slice(sent), ['/oauth/v1/public/access_token'])
      assert.equal(records.get(oauthKey), grant)
    } else {
      await waitFor(link.attempt, 'select_account')
      await assert.rejects(callback(input, null), /ECONNREFUSED/u)
      assert.equal(records.get(oauthKey), grant)
      await panel('', { action: 'select', attempt: link.attempt, id: '42' })
      await waitFor(link.attempt, 'authorized')
      assert.deepEqual(outbound.slice(sent), [
        '/oauth/v1/public/access_token',
        '/oauth/v1/resource/restrict/ai_accounts',
        '/oauth/v1/resource/restrict/ai_accounts?sub_member_id=42',
      ])
    }
  }
  expectedChallenge = null
  rejectCode = false
  const beforeToken = outbound.length

  const start = { action: 'begin', requestId: '2eddbd90-b214-4f75-897c-b3d8f12543ae' }
  const manual = (await (await panel('', start, null, true, true)).json()) as BybitAuthorizationAttempt
  const waiting = await waitFor(manual.attempt, 'enter_token')
  const token = 'manual-access-fixture'
  const submit = { action: 'submit_token', attempt: manual.attempt, token }
  for (const badOrigin of ['https://foreign.invalid', 'null']) {
    assert.equal((await panel('', submit, badOrigin, true, true)).status, 403)
  }
  assert.equal((await panel('', submit, undefined, false, true)).status, 403)
  assert.equal((await panel('', submit)).status, 403)
  assert.equal((await panel('?extra=1', submit, undefined, true, true)).status, 403)
  for (const invalid of ['bad\ntoken', 'code invalid', 'x'.repeat(4097), 'x'.repeat(8500)]) {
    assert.equal((await panel('', { ...submit, token: invalid }, undefined, true, true)).status, 422)
  }
  assert.equal((await panel('', { ...submit, attempt: 'a'.repeat(32) }, undefined, true, true)).status, 404)
  assert.equal(outbound.length, beforeToken)
  bearer = 'Bearer ' + token
  const accepted = await panel('', submit, null, true, true)
  assert.equal(accepted.status, 200)
  assert.equal(accepted.headers.get('cache-control'), 'no-store')
  assert.deepEqual(await accepted.json(), { attempt: manual.attempt, stage: 'authorizing' })
  assert.equal((await panel('', submit, undefined, true, true)).status, 422)
  await assert.rejects(callback(waiting, null), /ECONNREFUSED/u)
  assert.deepEqual(await waitFor(manual.attempt, 'select_account'), {
    attempt: manual.attempt,
    stage: 'select_account',
    accounts: [{ id: '42', label: 'UID 42' }],
  })
  assert.equal(records.size, 1)
  await panel('', { action: 'select', attempt: manual.attempt, id: '42' })
  await waitFor(manual.attempt, 'authorized')
  assert.deepEqual(outbound.slice(beforeToken), [
    '/oauth/v1/resource/restrict/ai_accounts',
    '/oauth/v1/resource/restrict/ai_accounts?sub_member_id=42',
  ])
  assert.deepEqual(records.get(oauthKey), {
    kind: 'grant',
    payload: {
      version: 1,
      env: 'testnet',
      uid: '42',
      apiKey: 'oauth-pair-fixture-key',
      apiSecret: 'oauth-pair-fixture-secret',
    },
  })
  assert.equal(readFileSync(source, 'utf8'), legacy)

  const savedBeforeFailure = records.get(oauthKey)
  accountLookupDenied = true
  const denied = (await (await panel('', { action: 'begin' })).json()) as BybitAuthorizationAttempt
  await waitFor(denied.attempt, 'enter_token')
  assert.equal((await panel('', { ...submit, attempt: denied.attempt }, undefined, true, true)).status, 200)
  assert.deepEqual(await waitFor(denied.attempt, 'failed'), {
    attempt: denied.attempt,
    stage: 'failed',
    reason: 'account_list',
  })
  assert.equal(records.get(oauthKey), savedBeforeFailure)
  accountLookupDenied = false

  const permissions = routes.get('/api/bybit-quant/settings')
  assert.ok(permissions)
  const diagnostics = async () =>
    (await permissions(new Request('http://127.0.0.1:8769/api/bybit-quant/settings?view=permissions'))).json()
  const currentRecord = records.get(oauthKey)
  assert.ok(currentRecord)
  detachAfterKeyRead = true
  assert.deepEqual(await diagnostics(), {
    status: 'verified',
    environment: 'testnet',
    access: 'read_write',
    permissions: ['Order', 'Position', 'AccountTransfer'],
    testnet: {
      ipBinding: 'unbound',
      orderPermission: 'reported',
      additionalPermissions: 'reported',
      availableBalance: 'non_positive',
    },
  })
  assert.equal(records.has(oauthKey), false)
  assert.equal(signedChecks, 2)
  records.set(oauthKey, currentRecord)
  detachAfterKeyRead = false
  ipResponse = ['203.0.113.11', '2001:db8::1']
  availableBalance = '24.0123'
  keyPermissions = { ContractTrade: ['Order', 'Position'], Wallet: [] }
  assert.deepEqual((await diagnostics()).testnet, {
    ipBinding: 'bound',
    orderPermission: 'reported',
    additionalPermissions: 'not_reported',
    availableBalance: 'positive',
  })
  ipResponse = ['*', '203.0.113.11']
  availableBalance = ''
  keyPermissions = { ContractTrade: ['Position'], UnknownGroup: {} }
  assert.deepEqual((await diagnostics()).testnet, {
    ipBinding: 'unknown',
    orderPermission: 'not_reported',
    additionalPermissions: 'unknown',
    availableBalance: 'unavailable',
  })
  assert.equal(signedChecks, 6)

  const interrupted = (await (await panel('', { action: 'begin' })).json()) as BybitAuthorizationAttempt
  const oldLink = await waitFor(interrupted.attempt, 'enter_token')
  await panel('', { action: 'cancel', attempt: interrupted.attempt })
  await waitFor(interrupted.attempt, 'cancelled')
  assert.equal((await panel('', { ...submit, attempt: interrupted.attempt }, undefined, true, true)).status, 422)
  await assert.rejects(callback(oldLink, null), /ECONNREFUSED/u)
  const saved = records.get(oauthKey)
  await unmount()
  assert.equal(flows.size, 0)
  assert.equal(routes.size, 0)
  mount()
  assert.equal(records.get(oauthKey), saved)
  assert.deepEqual(await (await panel()).json(), { connected: true, accountId: '42' })
  console.log(
    'ok managed Bybit OAuth: callback, manual PKCE, local token, account choice, host signing, cancellation and reload',
  )
} finally {
  await unmount()
  globalThis.fetch = priorFetch
  rmSync(root, { recursive: true, force: true })
}
