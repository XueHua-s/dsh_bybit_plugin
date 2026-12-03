/** Normal Host loading with synthetic files; never inspect an operator profile or use the network. */
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { apply } from '../dist/index.js'
import { resolveSettings } from '../dist/lib/host-config.js'
import { BybitTestnetOAuth } from '../dist/lib/bybit-oauth.js'
import { createStore, initialState } from '../dist/lib/state.js'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.ts'
import { vaultFixture } from './vault-fixture.ts'

const vault = vaultFixture()
const priorVault = process.env.BYBIT_QUANT_VAULT_KEY_FILE
process.env.BYBIT_QUANT_VAULT_KEY_FILE = vault.keyFile

const home = mkdtempSync(join(tmpdir(), 'bq-demo-defaults-'))
const names = [
  'DSH_HOME',
  'BYBIT_API_KEY',
  'BYBIT_API_SECRET',
  'BYBIT_DEMO_API_KEY',
  'BYBIT_DEMO_API_SECRET',
  'BYBIT_MAINNET_API_KEY',
  'BYBIT_MAINNET_API_SECRET',
  'BQ_FIXTURE_KEY',
  'BQ_FIXTURE_SECRET',
]
const previous = new Map(names.map((name) => [name, process.env[name]]))
const priorFetch = globalThis.fetch
let requests = 0
let checks = 0
const evidence: string[] = []
globalThis.fetch = async () => {
  requests++
  throw new Error('network forbidden in defaults test')
}
for (const name of names) delete process.env[name]
function write(file: string, value: unknown) {
  mkdirSync(dirname(file), { recursive: true })
  writeFileSync(file, JSON.stringify(value), { mode: 0o600 })
}
function root(label: string) {
  const directory = join(home, label)
  process.env.DSH_HOME = directory
  return join(directory, 'bybit-quant')
}
function credentials(env?: string) {
  return { apiKey: 'synthetic-profile-key', apiSecret: 'synthetic-profile-pair', ...(env ? { env } : {}) }
}
function history(marker?: string, extra: Record<string, unknown> = {}) {
  return {
    ...initialState(777, 1234),
    notes: ['legacy-local-paper-history'],
    fixture_environment: 'demo',
    ...(marker ? { env: marker } : {}),
    ...extra,
  }
}
function store(settings: ReturnType<typeof resolveSettings>) {
  return createStore({
    file: settings.stateFile,
    startingBalance: settings.paperBalanceUsd,
    environment: settings.env,
    ...(settings.legacyStateFile ? { readOnlyFallback: settings.legacyStateFile } : {}),
  })
}
async function host(config: Record<string, unknown>) {
  const tools = new Map<string, ToolDefinition>()
  const routes = new Map<string, (request: Request) => Response | Promise<Response>>()
  const disposers: Array<() => void | Promise<void>> = []
  const effect: PluginContext['effect'] = (mount) => {
    const dispose = mount()
    if (dispose) disposers.push(dispose)
  }
  const ctx: PluginContext = {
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
  try {
    apply(ctx, { aiEnabled: false, ...config })
    assert.ok(tools.has('quant_get_portfolio'))
    const route = routes.get('/api/bybit-quant')
    assert.ok(route)
    const health = (await (await route(new Request('http://localhost/api/bybit-quant?view=health'))).json()) as Record<
      string,
      unknown
    >
    const local = tools.get('quant_paper')
    assert.ok(local)
    const result = (await local.execute({ action: 'status' }, {})) as { book: { balanceUsd: number } }
    return { health, result }
  } finally {
    for (const dispose of disposers.toReversed()) await dispose()
  }
}
async function check(label: string, run: () => void | Promise<void>) {
  await run()
  checks++
  evidence.push(label)
}
try {
  await check('fresh Demo and Testnet keep independent defaults; Mainnet path unchanged', async () => {
    const base = root('fresh')
    const demo = resolveSettings({ env: 'demo' })
    assert.equal(demo.credentialsFile, join(base, 'demo/credentials.json'))
    assert.equal(demo.stateFile, join(base, 'demo/state.json'))
    assert.equal(demo.apiKeyEnv, 'BYBIT_DEMO_API_KEY')
    assert.equal(demo.apiSecretEnv, 'BYBIT_DEMO_API_SECRET')
    assert.equal(resolveSettings({ env: 'testnet' }).stateFile, join(base, 'state.json'))
    assert.equal(resolveSettings({ env: 'live' }).stateFile, join(base, 'live/state.json'))
    const actual = await host({ env: 'demo' })
    assert.equal(actual.health.hasKeys, false)
    assert.equal(actual.health.stateFile, demo.stateFile)
  })
  await check('seven frozen scenarios load through Host without misattributing unknown root history', async () => {
    for (const variant of [
      'testnet-pair',
      'testnet-state',
      'explicit-pair',
      'explicit-state',
      'demo-pair',
      'unmarked-pair',
    ]) {
      const base = root(variant)
      if (variant !== 'testnet-state')
        write(
          join(base, 'credentials.json'),
          credentials(variant === 'demo-pair' ? 'demo' : variant === 'unmarked-pair' ? undefined : 'testnet'),
        )
      write(join(base, 'state.json'), history())
      const before = readFileSync(join(base, 'state.json'))
      const explicitState = ['explicit-state', 'explicit-pair'].includes(variant)
        ? join(base, 'selected-state.json')
        : undefined
      if (explicitState) write(explicitState, history())
      const config = {
        env: 'demo',
        ...(explicitState ? { stateFile: explicitState } : {}),
        ...(variant === 'explicit-pair' ? { credentialsFile: join(base, 'selected-credentials.json') } : {}),
      }
      if (variant === 'explicit-pair') write(join(base, 'selected-credentials.json'), credentials('demo'))
      const settings = resolveSettings(config)
      const actual = await host(config)
      assert.equal(actual.health.hasKeys, variant === 'demo-pair' || variant === 'explicit-pair')
      assert.equal(actual.result.book.balanceUsd, explicitState ? 777 : 10000)
      assert.equal(store(settings).get().paper.balance, explicitState ? 777 : 10000)
      assert.deepEqual(readFileSync(join(base, 'state.json')), before)
      assert.equal(existsSync(join(base, 'demo/credentials.json')), false)
      assert.equal(existsSync(join(base, 'demo/state.json')), false)
    }
  })
  await check('default variables never borrow another environment; explicit override remains complete', async () => {
    root('variables')
    process.env.BYBIT_API_KEY = 'synthetic-testnet-key'
    process.env.BYBIT_API_SECRET = 'synthetic-testnet-pair'
    assert.equal(resolveSettings({ env: 'demo' }).fallbackApiKey, '')
    process.env.BYBIT_DEMO_API_KEY = 'synthetic-demo-key'
    process.env.BYBIT_DEMO_API_SECRET = 'synthetic-demo-pair'
    assert.equal(resolveSettings({ env: 'demo' }).fallbackApiKey, 'synthetic-demo-key')
    assert.equal(resolveSettings({ env: 'testnet' }).fallbackApiKey, 'synthetic-testnet-key')
    process.env.BQ_FIXTURE_KEY = 'synthetic-explicit-key'
    process.env.BQ_FIXTURE_SECRET = 'synthetic-explicit-pair'
    assert.equal(
      resolveSettings({ env: 'demo', apiKeyEnv: 'BQ_FIXTURE_KEY', apiSecretEnv: 'BQ_FIXTURE_SECRET' }).fallbackApiKey,
      'synthetic-explicit-key',
    )
    delete process.env.BYBIT_DEMO_API_SECRET
    assert.throws(() => resolveSettings({ env: 'demo' }), /configured as a pair/)
    for (const name of names.filter((variable) => variable !== 'DSH_HOME')) delete process.env[name]
    await host({ env: 'testnet' })
  })
  await check(
    'marked Demo history stays read-only until first atomic write to new target; restart prefers target',
    async () => {
      const base = root('marked-demo')
      const old = join(base, 'state.json')
      write(old, history('demo', { futureField: { retained: true } }))
      const before = readFileSync(old)
      const settings = resolveSettings({ env: 'demo' })
      assert.equal(settings.legacyStateFile, old)
      await Promise.all([host({ env: 'demo' }), host({ env: 'demo' })])
      assert.equal(existsSync(settings.stateFile), false)
      const opened = store(settings)
      assert.equal(opened.get().paper.balance, 777)
      opened.mutate((state) => state.notes.push('new-target-write'))
      assert.deepEqual(readFileSync(old), before)
      assert.deepEqual(JSON.parse(readFileSync(settings.stateFile, 'utf8')).futureField, { retained: true })
      write(old, history('testnet'))
      const restarted = resolveSettings({ env: 'demo' })
      assert.equal(restarted.legacyStateFile, undefined)
      assert.ok(store(restarted).get().notes.includes('new-target-write'))
      await host({ env: 'demo' })
    },
  )
  await check('mixed ownership preserves each file evidence and aligns OAuth and credential CLI targets', async () => {
    for (const [credentialEnv, stateEnv] of [
      ['testnet', 'demo'],
      ['demo', 'testnet'],
    ] as const) {
      const base = root(`mixed-${credentialEnv}`)
      const oldCredentials = join(base, 'credentials.json')
      const oldState = join(base, 'state.json')
      write(oldCredentials, credentials(credentialEnv))
      write(oldState, history(stateEnv))
      const bytes = [readFileSync(oldCredentials), readFileSync(oldState)]
      for (const env of ['demo', 'testnet'] as const) {
        const settings = resolveSettings({ env })
        const actual = await host({ env })
        assert.equal(actual.health.hasKeys, env === credentialEnv)
        assert.equal(settings.fallbackApiKey !== '', env === credentialEnv)
        assert.equal(actual.result.book.balanceUsd, env === stateEnv ? 777 : 10000)
        assert.equal(store(settings).get().paper.balance, env === stateEnv ? 777 : 10000)
        if (env === 'testnet') {
          assert.equal(new BybitTestnetOAuth(base).credentialsFile, settings.credentialsFile)
          const status = execFileSync(
            process.execPath,
            [fileURLToPath(new URL('../dist/cli/credentials.js', import.meta.url)), 'status'],
            { encoding: 'utf8', env: process.env },
          )
          assert.ok(status.includes(settings.credentialsFile))
          assert.ok(status.includes(env === credentialEnv ? 'apiKey   set' : 'apiKey   (empty)'))
          execFileSync(
            process.execPath,
            [fileURLToPath(new URL('../dist/cli/credentials.js', import.meta.url)), 'clear'],
            {
              env: process.env,
            },
          )
          assert.equal(resolveSettings({ env }).fallbackApiKey, '')
        }
      }
      assert.deepEqual(readFileSync(oldCredentials), bytes[0])
      assert.deepEqual(readFileSync(oldState), bytes[1])
      assert.equal(resolveSettings({ env: 'testnet' }).credentialsFile, join(base, 'testnet/credentials.json'))
    }
  })
  await check('authoritative empty targets do not resurrect old credentials or history', async () => {
    const base = root('new-targets')
    write(join(base, 'credentials.json'), credentials('demo'))
    write(join(base, 'state.json'), history('demo'))
    write(join(base, 'demo/credentials.json'), {})
    write(join(base, 'demo/state.json'), history('demo', { notes: ['new-wins'] }))
    const settings = resolveSettings({ env: 'demo' })
    assert.equal(settings.fallbackApiKey, '')
    assert.equal(settings.legacyStateFile, undefined)
    assert.deepEqual(store(settings).get().notes, ['new-wins'])
    await host({ env: 'demo' })
  })
  await check('contradictory or unexplained state markers never become an automatic source', async () => {
    for (const extra of [
      { env: 'demo', environment: 'testnet' },
      { env: 'demo', environment: 'mystery' },
      { env: 'mystery' },
      { env: 'demo', environment: 4 },
    ]) {
      const base = root(`conflict-${checks}-${JSON.stringify(extra).length}`)
      const old = join(base, 'state.json')
      write(old, history(undefined, extra))
      const before = readFileSync(old)
      const settings = resolveSettings({ env: 'demo' })
      assert.equal(settings.legacyStateFile, undefined)
      assert.equal(store(settings).get().paper.balance, 10000)
      await host({ env: 'demo' })
      assert.throws(() => store(resolveSettings({ env: 'demo', stateFile: old })), /different environment/)
      assert.deepEqual(readFileSync(old), before)
      assert.equal(
        readdirSync(base).some((name) => name.includes('.corrupt-')),
        false,
      )
    }
  })
  await check(
    'foreign explicit files reject without overwrite; refreshed legacy source rechecks identity',
    async () => {
      const base = root('strict')
      const old = join(base, 'state.json')
      write(old, history('demo'))
      const settings = resolveSettings({ env: 'demo' })
      const opened = store(settings)
      const before = readFileSync(old)
      write(join(base, 'other-credentials.json'), credentials('testnet'))
      assert.throws(
        () => resolveSettings({ env: 'demo', credentialsFile: join(base, 'other-credentials.json') }),
        /different environment/,
      )
      assert.deepEqual(readFileSync(old), before)
      write(old, history('testnet'))
      assert.throws(() => opened.refresh(), /different environment/)
      assert.equal(existsSync(settings.stateFile), false)
    },
  )
  assert.equal(requests, 0)
  console.log(JSON.stringify({ suite: 'demo-profile-defaults', checks, passed: evidence, networkRequests: requests }))
} finally {
  if (priorVault === undefined) delete process.env.BYBIT_QUANT_VAULT_KEY_FILE
  else process.env.BYBIT_QUANT_VAULT_KEY_FILE = priorVault
  vault.close()
  globalThis.fetch = priorFetch
  for (const [name, value] of previous) {
    if (value === undefined) delete process.env[name]
    else process.env[name] = value
  }
  rmSync(home, { recursive: true, force: true })
}
