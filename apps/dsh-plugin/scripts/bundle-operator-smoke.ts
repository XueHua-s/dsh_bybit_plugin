import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { mkdtempSync, readFileSync, statSync, writeFileSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { readSecretObject } from '../dist/lib/credential-vault.js'

/** Run the installed package scripts with a separate empty home and synthetic state. */
export function checkInstalledCommands(packageRoot: string, scratch: string): void {
  const home = mkdtempSync(join(scratch, 'operator-'))
  const keyRoot = mkdtempSync(join(scratch, 'vault-key-'))
  const keyFile = join(keyRoot, 'master')
  writeFileSync(keyFile, randomBytes(32).toString('base64') + '\n', { mode: 0o600 })
  const priorKey = process.env.BYBIT_QUANT_VAULT_KEY_FILE
  process.env.BYBIT_QUANT_VAULT_KEY_FILE = keyFile
  try {
    function run(name: string, args: string[], expectedStatus: number, input?: string): string {
      const result = spawnSync('npm', ['--silent', 'run', name, '--', ...args], {
        cwd: packageRoot,
        env: {
          PATH: process.env.PATH,
          HOME: home,
          DSH_HOME: home,
          npm_config_offline: 'true',
          BYBIT_QUANT_VAULT_KEY_FILE: keyFile,
        },
        encoding: 'utf8',
        input,
        timeout: 15_000,
      })
      assert.equal(result.status, expectedStatus, `installed ${name} command exited ${result.status}`)
      return result.stdout + result.stderr
    }

    // The missing grant reaches the OAuth handler without contacting the venue.
    assert.match(run('oauth', ['--env=live', 'accounts'], 1), /No Bybit live OAuth authorization/u)
    assert.match(run('sandbox:run', [], 2), /Usage: run-research-sandbox/u)

    const key = randomBytes(18).toString('hex') + '~K9!'
    const secret = randomBytes(28).toString('hex') + '~S5!'
    const messages = [
      run('credentials', ['key', '--stdin'], 0, key),
      run('credentials', ['secret', '--stdin'], 0, secret),
      run('credentials', ['status'], 0),
    ].join('\n')
    assert.match(messages, /apiSecret\s+set/u)
    assert.ok(!messages.includes(key.slice(-4)) && !messages.includes(secret.slice(-4)))
    const credentialPath = join(home, 'bybit-quant', 'credentials.json')
    assert.deepEqual(readSecretObject(credentialPath, { purpose: 'bybit-credentials', environment: 'testnet' }), {
      apiKey: key,
      apiSecret: secret,
      env: 'testnet',
    })
    assert.ok(
      !readFileSync(credentialPath, 'utf8').includes(key) && !readFileSync(credentialPath, 'utf8').includes(secret),
    )
    if (process.platform !== 'win32') assert.equal(statSync(credentialPath).mode & 0o077, 0)

    const testnetBytes = readFileSync(credentialPath)
    run('credentials', ['--env=demo', 'key', '--stdin'], 0, key)
    run('credentials', ['--env=demo', 'secret', '--stdin'], 0, secret)
    const demoPath = join(home, 'bybit-quant', 'demo', 'credentials.json')
    assert.deepEqual(readSecretObject(demoPath, { purpose: 'bybit-credentials', environment: 'demo' }), {
      apiKey: key,
      apiSecret: secret,
      env: 'demo',
    })
    assert.match(run('credentials', ['--env=demo', 'status'], 0), /env\s+demo/u)
    run('credentials', ['--env=demo', 'clear'], 0)
    assert.deepEqual(readSecretObject(demoPath, { purpose: 'bybit-credentials', environment: 'demo' }), { env: 'demo' })
    assert.deepEqual(readFileSync(credentialPath), testnetBytes)

    const state = join(home, 'state.json')
    const backup = join(home, 'saved.json')
    const manifest = backup + '.manifest.json'
    const original = '{"strategy":"fixture","trades":[{"id":1}]}\n'
    writeFileSync(state, original, { mode: 0o600 })
    run('backup', ['--', 'create', state, backup], 0)
    writeFileSync(state, '{}')
    run('backup', ['restore', manifest], 0)
    assert.equal(readFileSync(state, 'utf8'), original)
    writeFileSync(backup, 'changed')
    run('backup', ['restore', manifest], 1)
    assert.equal(readFileSync(state, 'utf8'), original)
  } finally {
    if (priorKey === undefined) delete process.env.BYBIT_QUANT_VAULT_KEY_FILE
    else process.env.BYBIT_QUANT_VAULT_KEY_FILE = priorKey
    rmSync(keyRoot, { recursive: true, force: true })
  }
}
