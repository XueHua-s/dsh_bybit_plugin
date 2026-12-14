/** Exercise the fixed system-process protocol against a synthetic atomic store, never login Keychain. */
import assert from 'node:assert/strict'
import { execFile, spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
const directory = realpathSync(mkdtempSync(join(tmpdir(), 'bq-keychain-protocol-')))
const realProcessProbe = `
  function probeOptions(options) {
    assert.ok(options.stdio === undefined || options.stdio === 'pipe');
    const size = typeof options.input === 'string' ? Buffer.byteLength(options.input) : options.input?.byteLength ?? 0;
    const child = 'let n=0;process.stdin.on("data",b=>n+=b.length);process.stdin.on("end",()=>{process.stdout.write(Buffer.from([0,255]));process.exitCode=n===Number(process.argv[1])?0:19})';
    const actual = realSpawnSync(process.execPath,['-e',child,String(size)],options);
    assert.equal(actual.status,0,'real Node stdin pipe must receive all bytes');
    assert.ok(Buffer.isBuffer(actual.stdout),'binary stdout must remain a Buffer');
    assert.deepEqual(actual.stdout,Buffer.from([0,255]));
  }
`
try {
  const hook = join(directory, 'isolated-store.cjs')
  // Test-owned code is the only injected boundary. Production always calls /usr/bin/security.
  writeFileSync(
    hook,
    `
    const fs = require('node:fs'), cp = require('node:child_process'), assert = require('node:assert/strict');
    const realSpawnSync = cp.spawnSync;
    ${realProcessProbe}
    Object.defineProperty(process, 'platform', {value:'darwin'});
    cp.spawnSync = (binary,args,options) => {
      assert.equal(binary,'/usr/bin/security'); assert.equal(options.env.PATH,'/usr/bin:/bin');
      assert.equal(options.env.DYLD_INSERT_LIBRARIES,undefined);
      probeOptions(options);
      if(args[0] === 'find-generic-password') {
        assert.deepEqual(args,['find-generic-password','-s','bybit-quant.local-vault','-a','local-master-v1','-w']);
        try { return {status:0,stdout:fs.readFileSync(process.env.SYNTHETIC_KEY_STORE)} } catch { return {status:44,stdout:Buffer.alloc(0)} }
      }
      assert.deepEqual(args,['-i']);
      const command = Buffer.isBuffer(options.input) ? options.input.toString('utf8') : options.input;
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
  assert.equal(existsSync(store), false, 'read-only access must leave the master absent')
  const results = await Promise.all(
    Array.from(
      { length: 4 },
      () =>
        new Promise<string>((resolve, reject) => {
          execFile(process.execPath, args, { env }, (error, stdout) =>
            error ? reject(new Error('synthetic_keychain_creator_failed')) : resolve(stdout.trim()),
          )
        }),
    ),
  )
  assert.equal(new Set(results).size, 1, 'concurrent creators read the same winner')
  assert.ok(/^[a-f0-9]{64}$/u.test(results[0]!), 'creator emits only the private comparison digest')
  const before = readFileSync(store)
  const existing = spawnSync(process.execPath, args, { env: { ...env, SYNTHETIC_READ_ONLY: '1' }, encoding: 'utf8' })
  assert.equal(existing.status, 0)
  assert.ok(existing.stdout.trim() === results[0], 'read-only access recovers the same winner')
  assert.ok(readFileSync(store).equals(before), 'read-only access preserves the master bytes')
  const explicit = spawnSync(process.execPath, args, {
    env: { ...env, BYBIT_QUANT_VAULT_KEY_FILE: join(directory, 'missing') },
    encoding: 'utf8',
  })
  assert.notEqual(explicit.status, 0, 'an invalid mount cannot use the OS item')
  assert.ok(readFileSync(store).equals(before), 'invalid explicit mount preserves the master bytes')

  const hostedHook = join(directory, 'isolated-hosted.cjs')
  writeFileSync(
    hostedHook,
    `
    const fs=require('node:fs'), cp=require('node:child_process'), assert=require('node:assert/strict');
    const realSpawnSync=cp.spawnSync;
    ${realProcessProbe}
    Object.defineProperty(process,'platform',{value:'darwin'});
    // Only this synthetic boundary maps the hosted macOS root into the test's physical directory.
    const realMkdtempSync=fs.mkdtempSync;
    const base=fs.realpathSync(require('node:path').dirname(process.env.SYNTHETIC_PREVIOUS_CHAIN));
    let hostedRoot;
    fs.mkdtempSync=(prefix,...options)=>{
      assert.equal(prefix,'/private/tmp/bybit-keychain-ci-');
      assert.equal(hostedRoot,undefined,'the hosted fixture creates exactly one temporary root');
      hostedRoot=realMkdtempSync(base+'/bybit-keychain-ci-',...options);
      return hostedRoot;
    };
    process.on('exit',()=>assert.ok(hostedRoot!==undefined&&!fs.existsSync(hostedRoot),'hosted temporary root is removed'));
    let selected=process.env.SYNTHETIC_PREVIOUS_CHAIN, search=[selected];
    const items=new Map();
    const empty=()=>({status:0,stdout:Buffer.alloc(0),stderr:Buffer.alloc(0)});
    const text=value=>({status:0,stdout:Buffer.from(value),stderr:Buffer.alloc(0)});
    cp.spawnSync=(binary,args,options)=>{
      assert.ok(binary==='/usr/bin/security'||binary==='uv','never execute a real system-store command');
      probeOptions(options);
      if(binary==='uv') {
        assert.ok(args.includes('--locked')&&args.includes('--tb=no'));
        assert.equal(options.env.BYBIT_QUANT_TEST_VAULT_BACKEND,'hosted-keychain');
        assert.equal(options.env.BYBIT_QUANT_VAULT_KEY_FILE,undefined);
        assert.equal(items.size,0,'setup probe is removed and no production master is pre-seeded');
        const lines=['initial_write','update_write','native_read'].flatMap(stage=>[0,1].map(index=>'credential_store stage='+stage+' index='+index+' rc=0 category=ok'));
        return {status:0,stdout:Buffer.from(lines.join('\\n')+'\\nREJECTED_RAW_STDOUT\\n'),stderr:Buffer.from('REJECTED_RAW_STDERR')};
      }
      assert.equal(options.env.PATH,'/usr/bin:/bin');
      if(args[0]==='-i') {
        const input=Buffer.isBuffer(options.input)?options.input.toString('utf8'):options.input;
        const words=input.trim().split(' '), command=words[0];
        assert.ok(!words.includes('-A')&&!words.includes('-U'));
        if(command==='create-keychain') {
          const file=words.at(-1);assert.equal(file,hostedRoot+'/temporary.keychain-db');
          fs.writeFileSync(file,'synthetic keychain',{mode:0o600});
        } else if(command==='unlock-keychain') assert.ok(fs.existsSync(words.at(-1)));
        else {
          assert.equal(command,'add-generic-password');
          const service=words[words.indexOf('-s')+1];
          assert.ok(service.startsWith('bybit-quant.ci-setup-'));
          assert.notEqual(service,'bybit-quant.local-vault');
          items.set(service,words[words.indexOf('-w')+1]);
        }
        return empty();
      }
      if(args[0]==='default-keychain') {
        if(args.includes('-s')) {selected=args.at(-1);return empty()}
        return text(JSON.stringify(selected)+'\\n');
      }
      if(args[0]==='list-keychains') {
        if(args.includes('-s')) {search=args.slice(args.indexOf('-s')+1);return empty()}
        return text(search.map(x=>JSON.stringify(x)).join('\\n')+'\\n');
      }
      if(args[0]==='find-generic-password') {
        const value=items.get(args[args.indexOf('-s')+1]);
        return value===undefined?{status:44,stdout:Buffer.alloc(0)}:text(value+'\\n');
      }
      if(args[0]==='delete-generic-password') {items.delete(args[args.indexOf('-s')+1]);return empty()}
      if(args[0]==='delete-keychain') {
        assert.equal(args[1],hostedRoot+'/temporary.keychain-db');fs.unlinkSync(args[1]);return empty();
      }
      assert.equal(args[0],'set-keychain-settings');return empty();
    };
    require('node:module').syncBuiltinESMExports();
  `,
    { mode: 0o600 },
  )
  const hosted = spawnSync(
    process.execPath,
    ['--require', hostedHook, fileURLToPath(new URL('./fixtures/hosted-keychain.ts', import.meta.url))],
    {
      env: {
        ...env,
        GITHUB_ACTIONS: 'true',
        RUNNER_ENVIRONMENT: 'github-hosted',
        SYNTHETIC_PREVIOUS_CHAIN: join(directory, 'previous.keychain-db'),
      },
      encoding: 'utf8',
      timeout: 30_000,
    },
  )
  assert.equal(
    hosted.status,
    0,
    'hosted fixture must pass real Node option parsing before its synthetic system boundary',
  )
  assert.ok(!hosted.stdout.includes('REJECTED_RAW_') && !hosted.stderr.includes('REJECTED_RAW_'))
  assert.ok(
    hosted.stdout.includes('ci_keychain stage=stage_coverage rc=0') &&
      hosted.stdout.includes('ci_keychain stage=cleanup rc=0'),
  )
  const { credentialStages } = await import('./fixtures/hosted-keychain.ts')
  const stages = credentialStages(Buffer.from(hosted.stdout))
  assert.equal(stages.complete, true)
  assert.equal(stages.lines.length, 6)
  for (let missing = 0; missing < 6; missing += 1)
    assert.equal(
      credentialStages(Buffer.from(stages.lines.filter((_, index) => index !== missing).join('\n'))).complete,
      false,
    )
  assert.equal(credentialStages(Buffer.from([...stages.lines, stages.lines[0]].join('\n'))).complete, false)
  console.log(
    'ok real Node stdin/binary boundary: four creators, absent-master/read-only safety, hosted setup/restore and all six finite stages; zero real Keychain calls',
  )
} finally {
  rmSync(directory, { recursive: true, force: true })
}
