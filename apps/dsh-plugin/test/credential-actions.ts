/** Full legacy/encrypted management-action matrix, all data and mounts disposable. */
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { BybitOAuth } from '../dist/lib/bybit-oauth.js'
import { writeSecretObject, readSecretObject } from '../dist/lib/credential-vault.js'
import type { SecretScope } from '../dist/lib/credential-envelope.js'
import { vaultFixture } from './vault-fixture.ts'
const vault = vaultFixture()
const home = realpathSync(mkdtempSync(join(tmpdir(), 'bq-secret-actions-')))
const oldKey = process.env.BYBIT_QUANT_VAULT_KEY_FILE
const oldHome = process.env.DSH_HOME
process.env.BYBIT_QUANT_VAULT_KEY_FILE = vault.keyFile
const cli = fileURLToPath(new URL('../dist/cli/credentials.js', import.meta.url))
const legacy = (file: string, value: Record<string, unknown>) => {
  mkdirSync(dirname(file), { recursive: true, mode: 0o700 })
  writeFileSync(file, JSON.stringify(value), { mode: 0o600 })
}
function command(env: string, action: string, expected = 0) {
  const result = spawnSync(process.execPath, [cli, `--env=${env}`, action], { env: process.env, encoding: 'utf8' })
  assert.equal(result.status, expected, `credentials ${env} ${action}`)
  return result.stdout
}
let groups = 0
try {
  for (const environment of ['demo', 'testnet', 'live'] as const)
    for (const encrypted of [false, true]) {
      const profile = join(home, `${environment}-${encrypted}`)
      process.env.DSH_HOME = profile
      const file = join(profile, 'bybit-quant', environment === 'testnet' ? '' : environment, 'credentials.json')
      const scope = { purpose: 'bybit-credentials', environment } as const
      const pair = { env: environment, apiKey: 'synthetic-action-key', apiSecret: 'synthetic-action-pair' }
      if (encrypted) await writeSecretObject(file, pair, scope)
      else legacy(file, pair)
      const before = readFileSync(file)
      assert.match(command(environment, 'status'), /apiSecret\s+set/)
      assert.deepEqual(readFileSync(file), before, 'status never migrates')
      command(environment, 'protect')
      assert.deepEqual(readSecretObject(file, scope), pair)
      const protectedBytes = readFileSync(file)
      command(environment, 'protect')
      assert.deepEqual(readFileSync(file), protectedBytes)
      for (let repeat = 0; repeat < 2; repeat++) {
        command(environment, 'clear')
        assert.deepEqual(readSecretObject(file, scope), { env: environment })
        assert.match(command(environment, 'status'), /apiSecret\s+\(empty\)/)
      }
      const empty = readFileSync(file)
      command(environment, 'protect', 1)
      assert.deepEqual(readFileSync(file), empty, 'protect refuses empty cleared pair')
      groups++
    }
  for (const encrypted of [false, true]) {
    const profile = join(home, `foreign-${encrypted}`)
    process.env.DSH_HOME = profile
    const file = join(profile, 'bybit-quant', 'demo', 'credentials.json')
    const pair = { env: 'testnet', apiKey: 'synthetic-foreign-key', apiSecret: 'synthetic-foreign-pair' }
    if (encrypted) await writeSecretObject(file, pair, { purpose: 'bybit-credentials', environment: 'testnet' })
    else legacy(file, pair)
    const before = readFileSync(file)
    for (const action of ['status', 'protect', 'clear']) {
      command('demo', action, 1)
      assert.deepEqual(readFileSync(file), before)
    }
    groups++
  }
  for (const environment of ['testnet', 'live'] as const)
    for (const encrypted of [false, true]) {
      const oauth = new BybitOAuth(join(home, `oauth-${environment}-${encrypted}`), environment)
      const cases: [string, SecretScope, Record<string, unknown>][] = [
        [
          oauth.tokenFile,
          { purpose: 'bybit-oauth-token', environment },
          {
            env: environment,
            access_token: 'synthetic-access',
            refresh_token: 'synthetic-refresh',
            created_at: 1234,
            expires_in: 3600,
            refresh_token_expires_in: 86400,
          },
        ],
        [
          oauth.credentialsFile,
          { purpose: 'bybit-credentials', environment },
          { env: environment, apiKey: 'synthetic-ai-key', apiSecret: 'synthetic-ai-pair' },
        ],
        [
          oauth.initFile,
          { purpose: 'bybit-oauth-init', environment },
          { state: 'synthetic-state', verifier: 'synthetic-verifier' },
        ],
        [
          oauth.callbackFile,
          { purpose: 'bybit-oauth-callback', environment },
          { state: 'synthetic-state', code: 'synthetic-code', code_verifier: 'synthetic-verifier' },
        ],
      ]
      for (const [file, scope, value] of cases) {
        if (encrypted) await writeSecretObject(file, value, scope)
        else legacy(file, value)
      }
      const before = cases.map(([file]) => readFileSync(file))
      assert.ok(Object.values(oauth.status()).every(Boolean))
      for (const [index, [file]] of cases.entries()) assert.deepEqual(readFileSync(file), before[index])
      assert.equal(await oauth.protect(), 4)
      const protectedBytes = cases.map(([file]) => readFileSync(file))
      assert.equal(await oauth.protect(), 4)
      for (const [index, [file]] of cases.entries()) assert.deepEqual(readFileSync(file), protectedBytes[index])
      for (let repeat = 0; repeat < 2; repeat++) {
        await oauth.clear()
        assert.ok(Object.values(oauth.status()).every((value) => !value))
        assert.equal(await oauth.protect(), 0)
      }
      groups++
    }
  for (const encrypted of [false, true])
    for (const foreignPurpose of ['bybit-oauth-token', 'bybit-credentials'] as const) {
      const oauth = new BybitOAuth(join(home, `oauth-foreign-${encrypted}-${foreignPurpose}`), 'testnet')
      const cases: [string, SecretScope, Record<string, unknown>][] = [
        [
          oauth.tokenFile,
          { purpose: 'bybit-oauth-token', environment: foreignPurpose === 'bybit-oauth-token' ? 'live' : 'testnet' },
          {
            env: foreignPurpose === 'bybit-oauth-token' ? 'live' : 'testnet',
            access_token: 'synthetic-foreign-access',
            refresh_token: 'synthetic-foreign-refresh',
            created_at: 1234,
            expires_in: 3600,
            refresh_token_expires_in: 86400,
          },
        ],
        [
          oauth.credentialsFile,
          { purpose: 'bybit-credentials', environment: foreignPurpose === 'bybit-credentials' ? 'live' : 'testnet' },
          {
            env: foreignPurpose === 'bybit-credentials' ? 'live' : 'testnet',
            apiKey: 'synthetic-foreign-key',
            apiSecret: 'synthetic-foreign-pair',
          },
        ],
      ]
      for (const [file, scope, value] of cases) {
        if (encrypted) await writeSecretObject(file, value, scope)
        else legacy(file, value)
      }
      const before = cases.map(([file]) => readFileSync(file))
      assert.throws(() => oauth.status())
      await assert.rejects(oauth.protect())
      await assert.rejects(oauth.clear())
      for (const [index, [file]] of cases.entries())
        assert.deepEqual(
          readFileSync(file),
          before[index],
          'one foreign record prevents deletion or migration of either file',
        )
      groups++
    }
  process.env.DSH_HOME = join(home, 'unmarked-testnet')
  const unmarked = join(process.env.DSH_HOME, 'bybit-quant', 'credentials.json')
  legacy(unmarked, { key: 'synthetic-unmarked-key', secret: 'synthetic-unmarked-pair' })
  assert.match(command('testnet', 'status'), /apiSecret\s+set/)
  command('testnet', 'protect')
  const protectedUnmarked = readFileSync(unmarked)
  command('testnet', 'protect')
  assert.deepEqual(readFileSync(unmarked), protectedUnmarked)
  assert.deepEqual(readSecretObject(unmarked, { purpose: 'bybit-credentials', environment: 'testnet' }), {
    key: 'synthetic-unmarked-key',
    secret: 'synthetic-unmarked-pair',
  })
  groups++
  process.env.DSH_HOME = join(home, 'candidate-a-exact-live')
  const wrongLive = new BybitOAuth(join(process.env.DSH_HOME, 'bybit-quant'), 'live')
  legacy(wrongLive.credentialsFile, {
    env: 'testnet',
    apiKey: 'synthetic-testnet-key',
    apiSecret: 'synthetic-testnet-pair',
  })
  legacy(wrongLive.tokenFile, {
    env: 'testnet',
    access_token: 'synthetic-testnet-access',
    refresh_token: 'synthetic-testnet-refresh',
  })
  const wrongLiveBefore = [readFileSync(wrongLive.credentialsFile), readFileSync(wrongLive.tokenFile)]
  for (const action of ['status', 'clear', 'protect']) command('live', action, 1)
  assert.throws(() => wrongLive.status())
  await assert.rejects(wrongLive.clear())
  await assert.rejects(wrongLive.protect())
  assert.deepEqual(readFileSync(wrongLive.credentialsFile), wrongLiveBefore[0])
  assert.deepEqual(readFileSync(wrongLive.tokenFile), wrongLiveBefore[1])
  groups++
  console.log(
    `ok ${groups} management action groups: legacy/encrypted, 3 credential + 2 OAuth environments, repeated status/protect/clear, foreign originals preserved`,
  )
} finally {
  if (oldKey === undefined) delete process.env.BYBIT_QUANT_VAULT_KEY_FILE
  else process.env.BYBIT_QUANT_VAULT_KEY_FILE = oldKey
  if (oldHome === undefined) delete process.env.DSH_HOME
  else process.env.DSH_HOME = oldHome
  vault.close()
  rmSync(home, { recursive: true, force: true })
}
