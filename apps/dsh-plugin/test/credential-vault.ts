/** Real AEAD + real filesystem/CLI tests; only public fixtures and a disposable mounted key. */
import assert from 'node:assert/strict'
import { execFile, spawn, spawnSync } from 'node:child_process'
import {
  chmodSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  readdirSync,
  realpathSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { openSecret, parseSecretJson, sealSecret, type SecretScope } from '../dist/lib/credential-envelope.js'
import { masterKey, decodeMasterKey } from '../dist/lib/credential-key-store.js'
import {
  protectSecretObject,
  readSecretObject,
  updateSecretObject,
  writeSecretObject,
} from '../dist/lib/credential-vault.js'
import { resolveSettings } from '../dist/lib/host-config.js'
import { BybitOAuth } from '../dist/lib/bybit-oauth.js'
import { readBybitPrivateSnapshot, writeBybitPrivateObject } from '../dist/lib/bybit-private-json.js'
import { vaultFixture } from './vault-fixture.ts'

const vault = vaultFixture()
const home = realpathSync(mkdtempSync(join(tmpdir(), 'bq-vault-test-')))
const oldKey = process.env.BYBIT_QUANT_VAULT_KEY_FILE
const oldHome = process.env.DSH_HOME
const oldFetch = globalThis.fetch
process.env.BYBIT_QUANT_VAULT_KEY_FILE = vault.keyFile
process.env.DSH_HOME = home
const scope = { purpose: 'bybit-credentials', environment: 'testnet' } as const
const file = join(home, 'bybit-quant', 'credentials.json')
const pair = { env: 'testnet', apiKey: 'synthetic-vault-api-key', apiSecret: 'synthetic-vault-api-pair' }
const cli = fileURLToPath(new URL('../dist/cli/credentials.js', import.meta.url))
function run(args: string[], input?: string, expected = 0) {
  const result = spawnSync(process.execPath, [cli, ...args], {
    input,
    encoding: 'utf8',
    env: process.env,
    timeout: 10_000,
  })
  assert.equal(result.status, expected, 'standalone credentials expected status')
  assert.ok(!`${result.stdout}${result.stderr}`.includes(pair.apiKey))
  assert.ok(!`${result.stdout}${result.stderr}`.includes(pair.apiSecret))
  return result.stdout + result.stderr
}
function legacy(path: string, value: unknown) {
  mkdirSync(dirname(path), { recursive: true, mode: 0o700 })
  writeFileSync(path, JSON.stringify(value), { mode: 0o600 })
}
const aliases = (path: string) => path.replace(/^\/private\/(tmp|var)\//u, '/$1/')
let checks = 0
async function check(label: string, action: () => void | Promise<void>) {
  await action()
  checks++
  console.log(`ok ${label}`)
}
try {
  await check('public interoperability vectors, exact AAD and strict envelope parsing', () => {
    const fixture = JSON.parse(
      readFileSync(new URL('./fixtures/credential-envelope-v1.json', import.meta.url), 'utf8'),
    ) as {
      key_bytes: number[]
      cases: {
        payload: Record<string, unknown>
        envelope: Record<string, unknown> & SecretScope & { context: string }
      }[]
    }
    writeFileSync(vault.keyFile, Buffer.from(fixture.key_bytes).toString('base64') + '\n')
    for (const item of fixture.cases) {
      const expected = {
        purpose: item.envelope.purpose,
        environment: item.envelope.environment,
        context: item.envelope.context,
      }
      assert.deepEqual(openSecret(item.envelope, file, expected), item.payload)
      assert.throws(
        () => openSecret(item.envelope, file, { ...expected, environment: 'live' }),
        /invalid or unavailable/,
      )
      assert.throws(
        () => openSecret(item.envelope, file, { ...expected, purpose: 'bybit-oauth-token' }),
        /invalid or unavailable/,
      )
      assert.throws(
        () => openSecret(item.envelope, file, { ...expected, context: 'wrong-profile' }),
        /invalid or unavailable/,
      )
      for (const change of [
        { extra: true },
        { tag: 'AAAA' },
        { nonce: 'AAAA' },
        { ciphertext: '!!!!' },
        { format: 'v2' },
        { tag: String(item.envelope.tag).replace(/^./u, 'A') },
      ])
        assert.throws(() => openSecret({ ...item.envelope, ...change }, file, expected), /invalid or unavailable/)
    }
    assert.throws(() => parseSecretJson(Buffer.from('{"env":"demo","env":"testnet"}')), /invalid or unavailable/)
    assert.throws(() => parseSecretJson(Buffer.from('{"e\\u006ev":1,"env":2}')), /invalid or unavailable/)
    assert.throws(() => parseSecretJson(Buffer.from([0xff])), /encoded data/)
  })
  await check('every sensitive CLI write is encrypted; environment lookup/status/clear remain usable', () => {
    run(['key', '--stdin'], pair.apiKey)
    run(['secret', '--stdin'], pair.apiSecret)
    const raw = readFileSync(file, 'utf8')
    assert.ok(!raw.includes(pair.apiKey) && !raw.includes(pair.apiSecret))
    assert.deepEqual(readSecretObject(file, scope), pair)
    assert.equal(resolveSettings({ env: 'testnet' }).fallbackApiKey, pair.apiKey)
    assert.match(run(['status']), /apiSecret\s+set/)
    for (const env of ['demo', 'live'] as const) {
      run([`--env=${env}`, 'key', '--stdin'], 'other-fixture-key')
      run([`--env=${env}`, 'secret', '--stdin'], 'other-fixture-pair')
    }
    assert.equal(resolveSettings({ env: 'demo' }).fallbackApiKey, 'other-fixture-key')
    assert.equal(resolveSettings({ env: 'live' }).fallbackApiKey, 'other-fixture-key')
    run(['clear'])
    assert.deepEqual(readSecretObject(file, scope), { env: 'testnet' })
    assert.equal(resolveSettings({ env: 'testnet' }).fallbackApiKey, '')
  })
  await check(
    'legacy migration requires opt-in, verifies round-trip, preserves bytes on failure and is idempotent',
    async () => {
      legacy(file, pair)
      const before = readFileSync(file)
      process.env.BYBIT_QUANT_VAULT_KEY_FILE = join(home, 'missing-key')
      assert.equal(
        resolveSettings({ env: 'testnet' }).fallbackApiKey,
        pair.apiKey,
        'plaintext read never requests a key',
      )
      assert.deepEqual(readFileSync(file), before)
      run(['protect'], undefined, 1)
      assert.deepEqual(readFileSync(file), before)
      process.env.BYBIT_QUANT_VAULT_KEY_FILE = vault.keyFile
      run(['protect'])
      const protectedBytes = readFileSync(file)
      run(['protect'])
      assert.deepEqual(readFileSync(file), protectedBytes)
      assert.deepEqual(readSecretObject(file, scope), pair)
      assert.deepEqual(
        readdirSync(dirname(file)).filter(
          (name) => name.includes('write') || name.includes('lock') || name.includes('bak'),
        ),
        [],
      )
      const first = sealSecret(pair, file, scope)
      assert.notEqual(first.nonce, sealSecret(pair, file, scope).nonce)
      await protectSecretObject(file, scope, () => {})
    },
  )
  await check(
    'explicit bad keys cannot fall back or initialize; missing encrypted fallback keeps empty Host readable',
    () => {
      process.env.BYBIT_QUANT_VAULT_KEY_FILE = join(home, 'missing-key')
      assert.throws(() => readSecretObject(file, scope), /invalid or unavailable/)
      const settings = resolveSettings({ env: 'testnet' })
      assert.equal(settings.fallbackApiKey, '')
      assert.equal(settings.fallbackCredentialSource, 'protected credentials unavailable')
      assert.ok(settings.fallbackCredentialError)
      const empty = resolveSettings({ env: 'demo', credentialsFile: join(home, 'empty', 'none') })
      assert.equal(empty.fallbackApiKey, '')
      process.env.BYBIT_QUANT_VAULT_KEY_FILE = vault.keyFile
      for (const malformed of [
        '',
        'x',
        Buffer.alloc(31).toString('base64'),
        Buffer.alloc(32).toString('base64') + '\n\n',
      ])
        assert.throws(() => decodeMasterKey(Buffer.from(malformed)), /unavailable/)
      chmodSync(vault.keyFile, 0o644)
      assert.throws(() => masterKey(file, true), /unavailable/)
      chmodSync(vault.keyFile, 0o600)
      const link = join(dirname(vault.keyFile), 'link')
      symlinkSync(vault.keyFile, link)
      process.env.BYBIT_QUANT_VAULT_KEY_FILE = link
      assert.throws(() => masterKey(file, true), /unavailable/)
      process.env.BYBIT_QUANT_VAULT_KEY_FILE = vault.keyFile
      const beside = join(dirname(file), 'master')
      writeFileSync(beside, readFileSync(vault.keyFile), { mode: 0o600 })
      process.env.BYBIT_QUANT_VAULT_KEY_FILE = beside
      assert.throws(() => masterKey(file, true), /unavailable/)
      if (process.platform === 'darwin' && home.startsWith('/private/')) {
        process.env.BYBIT_QUANT_VAULT_KEY_FILE = aliases(beside)
        assert.throws(() => masterKey(file, true), /unavailable/, 'aliased key cannot bypass physical separation')
        process.env.BYBIT_QUANT_VAULT_KEY_FILE = beside
        assert.throws(
          () => masterKey(aliases(file), true),
          /unavailable/,
          'aliased record cannot bypass physical separation',
        )
        process.env.BYBIT_QUANT_VAULT_KEY_FILE = aliases(vault.keyFile)
        assert.equal(
          masterKey(aliases(join(home, 'not-yet-created', 'record')), true).length,
          32,
          'separate mounted key permits an absent destination suffix',
        )
      }
      process.env.BYBIT_QUANT_VAULT_KEY_FILE = vault.keyFile
      rmSync(beside)
    },
  )
  await check(
    'concurrent CLI key halves merge under the file fence; concurrent source mutation is rejected',
    async () => {
      legacy(file, { env: 'testnet' })
      // Actual stdin travels through separate processes; no secret command arguments.
      const children = ['key', 'secret'].map(
        (field) =>
          new Promise<void>((resolve, reject) => {
            execFile(process.execPath, [cli, field, '--stdin'], { env: process.env }, (error) =>
              error ? reject(error) : resolve(),
            ).stdin!.end(field === 'key' ? pair.apiKey : pair.apiSecret)
          }),
      )
      await Promise.all(children)
      assert.deepEqual(readSecretObject(file, scope), pair)
      const before = readBybitPrivateSnapshot(file)!
      legacy(file, { ...pair, env: 'demo' })
      await assert.rejects(
        writeBybitPrivateObject(file, sealSecret(pair, file, scope), before),
        /Could not safely write/,
      )
      assert.equal(JSON.parse(readFileSync(file, 'utf8')).env, 'demo')
      legacy(file, pair)
      await assert.rejects(
        updateSecretObject(file, scope, () => {
          legacy(file, pair)
          return pair
        }),
        /Could not safely write/,
      )
    },
  )
  await check('a killed lease holder releases its OS lock and the next normal CLI write succeeds', async () => {
    await writeSecretObject(file, pair, scope)
    const before = readFileSync(file)
    const leaseModule = new URL('../dist/lib/credential-lease.js', import.meta.url).href
    const child = spawn(
      process.execPath,
      [
        '--input-type=module',
        '-e',
        `import {credentialLease} from ${JSON.stringify(leaseModule)}; await credentialLease(process.env.VAULT_TEST_RECORD); process.stdout.write('locked\\n'); setInterval(()=>{},1000)`,
      ],
      { env: { ...process.env, VAULT_TEST_RECORD: file }, stdio: ['ignore', 'pipe', 'pipe'] },
    )
    await new Promise<void>((resolve, reject) => {
      const timeout = setTimeout(() => {
        child.kill('SIGKILL')
        reject(new Error('lease test timeout'))
      }, 5000)
      child.stdout.once('data', () => {
        clearTimeout(timeout)
        resolve()
      })
      child.once('error', reject)
    })
    const exited = new Promise<void>((resolve) =>
      child.once('exit', (_code, signal) => {
        assert.equal(signal, 'SIGKILL')
        resolve()
      }),
    )
    child.kill('SIGKILL')
    await exited
    assert.deepEqual(readFileSync(file), before)
    run(['secret', '--stdin'], pair.apiSecret)
    assert.deepEqual(readSecretObject(file, scope), pair)
  })
  await check(
    'OAuth legacy tokens/pending/AI pair migrate, refresh securely and keep failed refresh unchanged',
    async () => {
      const oauth = new BybitOAuth(join(home, 'oauth'), 'testnet')
      const token = {
        env: 'testnet',
        access_token: 'synthetic-oauth-access',
        refresh_token: 'synthetic-oauth-refresh',
        expires_in: 1,
        refresh_token_expires_in: 86400,
        created_at: Math.floor(Date.now() / 1000) - 120,
      }
      legacy(oauth.tokenFile, token)
      legacy(oauth.initFile, { state: 'synthetic-state', verifier: 'synthetic-verifier' })
      legacy(oauth.callbackFile, {
        state: 'synthetic-state',
        code: 'synthetic-code',
        code_verifier: 'synthetic-verifier',
      })
      legacy(oauth.credentialsFile, pair)
      assert.equal(await oauth.protect(), 4)
      assert.equal(await oauth.protect(), 4)
      assert.ok(!readFileSync(oauth.tokenFile, 'utf8').includes(token.refresh_token))
      const before = readFileSync(oauth.tokenFile)
      globalThis.fetch = async () => new Response('{}', { status: 503 })
      await assert.rejects(oauth.accounts())
      assert.deepEqual(readFileSync(oauth.tokenFile), before)
      globalThis.fetch = async (url) =>
        new Response(
          JSON.stringify({
            result: String(url).endsWith('/refresh_token')
              ? { access_token: 'refreshed-access-fixture', refresh_token: 'refreshed-refresh-fixture' }
              : { accounts: [] },
          }),
        )
      assert.deepEqual(await oauth.accounts(), [])
      assert.equal(
        readSecretObject(oauth.tokenFile, { purpose: 'bybit-oauth-token', environment: 'testnet' })?.access_token,
        'refreshed-access-fixture',
      )
      assert.equal(oauth.status()['bybit-oauth-token'], true)
      await oauth.clear()
      assert.equal(oauth.status()['bybit-oauth-token'], false)
      legacy(oauth.tokenFile, { ...token, env: 'live' })
      const foreign = readFileSync(oauth.tokenFile)
      assert.throws(() => oauth.status(), /different environment/)
      await assert.rejects(oauth.clear(), /different environment/)
      assert.deepEqual(readFileSync(oauth.tokenFile), foreign, 'clear cannot delete a wrong-environment legacy token')
      await writeSecretObject(file, pair, scope)
    },
  )
  console.log(`credential vault: ${checks} real-crypto filesystem/CLI groups passed; zero OS-store/account calls`)
} finally {
  if (oldKey === undefined) delete process.env.BYBIT_QUANT_VAULT_KEY_FILE
  else process.env.BYBIT_QUANT_VAULT_KEY_FILE = oldKey
  if (oldHome === undefined) delete process.env.DSH_HOME
  else process.env.DSH_HOME = oldHome
  globalThis.fetch = oldFetch
  vault.close()
  rmSync(home, { recursive: true, force: true })
}
