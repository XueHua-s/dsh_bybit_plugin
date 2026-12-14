import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { apply } from '../dist/index.js'
import { BYBIT_OAUTH_ACTION_HEADER, BYBIT_OAUTH_ACTION_PATH } from '../src/bybit-oauth-panel-contract.ts'
import type { PluginContext } from '../src/host-runtime.ts'
import type { BybitAuthorizationService } from '../src/lib/bybit-managed-authorization.ts'

const [root, mode, env = 'testnet'] = process.argv.slice(2)
assert.ok(root && mode && (env === 'testnet' || env === 'live'))
const fixture: unknown = JSON.parse(readFileSync(0, 'utf8'))
assert.ok(fixture !== null && typeof fixture === 'object' && 'link' in fixture && 'pair' in fixture)
const { pair, link } = fixture
assert.ok(typeof link === 'string' && pair !== null && typeof pair === 'object')
assert.ok('api_key' in pair && 'api_secret' in pair)
const routes = new Map<string, (request: Request) => Response | Promise<Response>>()
const disposers: Array<() => void | Promise<void>> = []
const authorization: BybitAuthorizationService = {
  registerFlow() {
    return () => {}
  },
  async begin() {
    throw new Error('native_link_cannot_start_oauth')
  },
}
const effect: PluginContext['effect'] = (install) => {
  const close = install()
  if (close !== undefined) disposers.unshift(close)
}
const context: PluginContext = {
  effect,
  credentials: {
    async resolve() {
      return undefined
    },
    async readRecord(key) {
      assert.equal(key, `bybit-quant/bybit-${env}`)
      return {
        kind: 'grant',
        payload: {
          version: 1,
          env,
          uid: mode === 'other-uid' ? '81234569' : '81234567',
          apiKey: pair.api_key,
          apiSecret: pair.api_secret,
        },
      }
    },
  },
  systemPrompt: { section() {} },
  tools: { register() {} },
  inject(_names, receive) {
    receive({
      effect,
      authorization,
      connection: {
        fetch: {
          register(route) {
            routes.set(route.path, route.fetch)
          },
        },
      },
    })
  },
}

const originalFetch = globalThis.fetch
globalThis.fetch = async () => {
  throw new Error('handoff fixture attempted a network request')
}
try {
  apply(context, { env, credentialsFile: join(root, 'unused.json'), stateFile: join(root, 'state.json') })
  const handler = routes.get(BYBIT_OAUTH_ACTION_PATH)
  assert.ok(handler)
  const code = mode === 'wrong-code' ? link.slice(0, -1) + (link.endsWith('0') ? '1' : '0') : link
  const origin = mode === 'remote' ? 'https://trusted.example' : 'http://127.0.0.1:8769'
  const desktop = env === 'live' && mode !== 'remote'
  const result = await handler(
    new Request((desktop ? 'http://dsh.internal' : origin) + BYBIT_OAUTH_ACTION_PATH, {
      method: 'POST',
      headers: {
        ...(desktop ? { host: '127.0.0.1:8769' } : { origin }),
        'content-type': 'application/json',
        [BYBIT_OAUTH_ACTION_HEADER]: '1',
      },
      body: JSON.stringify({ action: 'link_owner', code }),
    }),
  )
  assert.equal(result.status, mode === 'valid' ? 200 : mode === 'remote' ? 403 : 409)
  assert.deepEqual(
    await result.json(),
    mode === 'valid'
      ? { linked: true }
      : { code: mode === 'remote' ? 'forbidden' : 'native_oauth_handoff_unavailable' },
  )
  process.stdout.write('built_host_bybit_owner_handoff_ok\n')
} finally {
  globalThis.fetch = originalFetch
  for (const dispose of disposers) await dispose()
}
