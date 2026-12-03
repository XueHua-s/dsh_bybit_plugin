/** Exercise the fixed system-process protocol against a synthetic atomic store, never login Keychain. */
import assert from 'node:assert/strict'
import { execFile, spawnSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
const directory = realpathSync(mkdtempSync(join(tmpdir(), 'bq-keychain-protocol-')))
try {
  const hook = join(directory, 'isolated-store.cjs')
  // Test-owned code is the only injected boundary. Production always calls /usr/bin/security.
  writeFileSync(
    hook,
    `
    const fs = require('node:fs'), cp = require('node:child_process'), assert = require('node:assert/strict');
    Object.defineProperty(process, 'platform', {value:'darwin'});
    cp.spawnSync = (binary,args,options) => {
      assert.equal(binary,'/usr/bin/security'); assert.equal(options.env.PATH,'/usr/bin:/bin');
      assert.equal(options.env.DYLD_INSERT_LIBRARIES,undefined);
      if(args[0] === 'find-generic-password') {
        assert.deepEqual(args,['find-generic-password','-s','bybit-quant.local-vault','-a','local-master-v1','-w']);
        try { return {status:0,stdout:fs.readFileSync(process.env.SYNTHETIC_KEY_STORE)} } catch { return {status:44,stdout:Buffer.alloc(0)} }
      }
      assert.deepEqual(args,['-i']);
      const command = options.input;
      const match = /^add-generic-password -s bybit-quant\\.local-vault -a local-master-v1 -w ([A-Za-z0-9+/]{43}=)\\n$/.exec(command);
      assert.ok(match); assert.equal(command.includes('-U'),false);
      try {fs.writeFileSync(process.env.SYNTHETIC_KEY_STORE,match[1]+'\\n',{flag:'wx',mode:0o600})} catch(e) {assert.equal(e.code,'EEXIST')}
      return {status:0,stdout:Buffer.alloc(0)};
    };
    require('node:module').syncBuiltinESMExports();
  `,
    { mode: 0o600 },
  )
  const module = fileURLToPath(new URL('../dist/lib/credential-key-store.js', import.meta.url))
  const store = join(directory, 'synthetic-os-item')
  const env: NodeJS.ProcessEnv = {
    ...process.env,
    SYNTHETIC_KEY_STORE: store,
    SYNTHETIC_RECORD: join(directory, 'records', 'credentials.json'),
  }
  delete env.BYBIT_QUANT_VAULT_KEY_FILE
  mkdirSync(join(directory, 'records'), { mode: 0o700 })
  const code = `import {masterKey} from ${JSON.stringify(new URL(`file://${module}`).href)}; import{createHash}from'node:crypto'; const key=masterKey(process.env.SYNTHETIC_RECORD,process.env.SYNTHETIC_READ_ONLY!=='1'); console.log(createHash('sha256').update(key).digest('hex')); key.fill(0)`
  const args = ['--require', hook, '--input-type=module', '-e', code]
  const readOnly = spawnSync(process.execPath, args, { env: { ...env, SYNTHETIC_READ_ONLY: '1' }, encoding: 'utf8' })
  assert.notEqual(readOnly.status, 0, 'decrypt cannot initialize a missing item')
  const results = await Promise.all(
    Array.from(
      { length: 4 },
      () =>
        new Promise<string>((resolve, reject) => {
          execFile(process.execPath, args, { env }, (error, stdout) => (error ? reject(error) : resolve(stdout.trim())))
        }),
    ),
  )
  assert.equal(new Set(results).size, 1, 'concurrent creators read the same winner')
  assert.match(results[0]!, /^[a-f0-9]{64}$/u)
  const before = readFileSync(store)
  const existing = spawnSync(process.execPath, args, { env: { ...env, SYNTHETIC_READ_ONLY: '1' }, encoding: 'utf8' })
  assert.equal(existing.status, 0)
  assert.equal(existing.stdout.trim(), results[0])
  assert.deepEqual(readFileSync(store), before)
  const explicit = spawnSync(process.execPath, args, {
    env: { ...env, BYBIT_QUANT_VAULT_KEY_FILE: join(directory, 'missing') },
    encoding: 'utf8',
  })
  assert.notEqual(explicit.status, 0, 'an invalid mount cannot use the OS item')
  assert.deepEqual(readFileSync(store), before)
  console.log(
    'ok mocked macOS fixed-binary/stdin/no-update protocol: four real processes share one atomic winner; no real Keychain calls',
  )
} finally {
  rmSync(directory, { recursive: true, force: true })
}
