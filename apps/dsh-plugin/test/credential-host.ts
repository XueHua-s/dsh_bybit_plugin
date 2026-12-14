/** Normal Host tool resolution with encrypted fallback and unchanged DSH credential precedence. */
import assert from 'node:assert/strict'
import { mkdtempSync, realpathSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { apply } from '../dist/index.js'
import { writeSecretObject } from '../dist/lib/credential-vault.js'
import { vaultFixture } from './vault-fixture.ts'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.ts'

const vault = vaultFixture()
const home = realpathSync(mkdtempSync(join(tmpdir(), 'bq-vault-host-')))
const prior = process.env.BYBIT_QUANT_VAULT_KEY_FILE
const priorFetch = globalThis.fetch
const tools = new Map<string, ToolDefinition>()
const routes = new Map<string, (request: Request) => Response | Promise<Response>>()
const disposers: Array<() => void | Promise<void>> = []
let managed = false
let variables = false
let signed = 0
let expectedKey = 'synthetic-encrypted-key'
process.env.BYBIT_QUANT_VAULT_KEY_FILE = vault.keyFile
const source = join(home, 'credentials.json')
const effect: PluginContext['effect'] = (start) => {
  const dispose = start()
  if (dispose) disposers.push(dispose)
}
const context: PluginContext = {
  credentials: {
    async readRecord() {
      return managed
        ? {
            kind: 'grant',
            payload: {
              version: 1,
              env: 'testnet',
              uid: '12345',
              apiKey: 'synthetic-managed-key',
              apiSecret: 'synthetic-managed-pair',
            },
          }
        : undefined
    },
    async resolve(name) {
      return variables
        ? { value: name.endsWith('KEY') ? 'synthetic-variable-key' : 'synthetic-variable-pair' }
        : undefined
    },
  },
  systemPrompt: { section() {} },
  tools: {
    register(tool) {
      tools.set(tool.name, tool)
    },
  },
  effect,
  inject(_dependencies, receive) {
    receive({
      effect,
      connection: {
        fetch: {
          register(route) {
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
async function mount() {
  for (const dispose of disposers.splice(0).toReversed()) await dispose()
  tools.clear()
  apply(context, {
    env: 'testnet',
    credentialsFile: source,
    stateFile: join(home, 'state.json'),
    apiKeyEnv: 'VAULT_HOST_KEY',
    apiSecretEnv: 'VAULT_HOST_SECRET',
  })
}
async function account() {
  const tool = tools.get('bybit_account')
  assert.ok(tool)
  return (await tool.execute({ view: 'key' }, {})) as Record<string, unknown>
}
try {
  await writeSecretObject(
    source,
    { env: 'testnet', apiKey: expectedKey, apiSecret: 'synthetic-encrypted-pair' },
    { purpose: 'bybit-credentials', environment: 'testnet' },
  )
  globalThis.fetch = async (input, init) => {
    const url = new URL(String(input))
    assert.equal(url.origin, 'https://api-testnet.bybit.com')
    assert.equal(url.pathname, '/v5/user/query-api')
    assert.equal(init?.method, 'GET')
    const headers = new Headers(init?.headers)
    assert.equal(headers.get('X-BAPI-API-KEY'), expectedKey)
    assert.ok(headers.get('X-BAPI-SIGN'))
    signed++
    return new Response(
      JSON.stringify({ retCode: 0, result: { readOnly: 1, permissions: { ContractTrade: ['Order'] } } }),
    )
  }
  await mount()
  assert.equal((await account()).readOnly, true)
  assert.equal(signed, 1, 'normal Host signs using decrypted fallback')
  process.env.BYBIT_QUANT_VAULT_KEY_FILE = join(home, 'missing-key')
  managed = true
  expectedKey = 'synthetic-managed-key'
  await mount()
  assert.equal(
    (await account()).readOnly,
    true,
    'managed OAuth remains preferred even when the standalone key is unavailable',
  )
  managed = false
  variables = true
  expectedKey = 'synthetic-variable-key'
  await mount()
  assert.equal((await account()).readOnly, true, 'Harness variable pair remains preferred over unavailable file')
  variables = false
  await mount()
  const before = signed
  const unavailable = await account()
  assert.equal(unavailable.ok, false)
  assert.equal(signed, before, 'unavailable decryption never signs or uses an incomplete fallback')
  const health = routes.get('/api/bybit-quant')
  assert.ok(health)
  const observed = (await (await health(new Request('http://localhost/api/bybit-quant?view=health'))).json()) as Record<
    string,
    unknown
  >
  assert.equal(observed.hasKeys, false)
  console.log(
    'ok real Host encrypted source, managed OAuth and Harness pair priority, unavailable ciphertext read-only status',
  )
} finally {
  for (const dispose of disposers.splice(0).toReversed()) await dispose()
  globalThis.fetch = priorFetch
  if (prior === undefined) delete process.env.BYBIT_QUANT_VAULT_KEY_FILE
  else process.env.BYBIT_QUANT_VAULT_KEY_FILE = prior
  vault.close()
  rmSync(home, { recursive: true, force: true })
}
