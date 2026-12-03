/** Disposable GitHub-hosted OS fixture. Never invoke against a local user's Keychain. */
import { spawnSync } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { chmodSync, existsSync, lstatSync, mkdirSync, mkdtempSync, rmSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { privateDirectory } from '../../dist/lib/credential-key-store.js'

function diagnostic(stage: string, rc: number): void {
  console.log(`ci_keychain stage=${stage} rc=${rc}`)
}

export function keychainList(raw: Buffer): string[] {
  return raw
    .toString('utf8')
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const value: unknown = JSON.parse(line)
      if (typeof value !== 'string' || !value.startsWith('/')) throw new Error('invalid_keychain_preference')
      return value
    })
}

export function credentialStages(raw: Buffer): { lines: string[]; complete: boolean } {
  const finite =
    /^[.FEsxX]*(credential_store stage=(?:initial_write|update_write|native_read) index=[01] rc=-?\d{1,3} category=(?:ok|secure_storage_unavailable|permission_denied|output_exposed|other_failure|timeout|consumer_mismatch))$/u
  const lines: string[] = []
  for (const line of raw.toString('utf8').split('\n')) {
    const match = finite.exec(line)
    if (match !== null) lines.push(match[1]!)
  }
  const expected = ['initial_write', 'update_write', 'native_read'].flatMap((stage) =>
    [0, 1].map((index) => `credential_store stage=${stage} index=${index} rc=0 category=ok`),
  )
  return { lines, complete: JSON.stringify(lines.toSorted()) === JSON.stringify(expected.toSorted()) }
}

function security(stage: string, args: string[], input?: string) {
  const env: NodeJS.ProcessEnv = { PATH: '/usr/bin:/bin', LANG: 'C' }
  for (const name of ['HOME', 'USER', 'LOGNAME']) if (process.env[name] !== undefined) env[name] = process.env[name]
  const result = spawnSync('/usr/bin/security', args, {
    input,
    env,
    encoding: 'buffer',
    timeout: 15_000,
    maxBuffer: 4096,
  })
  const rc = result.status ?? -1
  diagnostic(stage, rc)
  return { ok: rc === 0 && result.error === undefined, stdout: result.stdout ?? Buffer.alloc(0) }
}

function checked(stage: string, args: string[], input?: string): Buffer {
  const result = security(stage, args, input)
  if (!result.ok) throw new Error('keychain_stage_failed')
  return result.stdout
}

function verify(stage: string, condition: boolean): void {
  diagnostic(stage, condition ? 0 : 1)
  if (!condition) throw new Error('keychain_verification_failed')
}

export function main(): void {
  if (
    process.platform !== 'darwin' ||
    process.env.GITHUB_ACTIONS !== 'true' ||
    process.env.RUNNER_ENVIRONMENT !== 'github-hosted' ||
    process.env.BYBIT_QUANT_VAULT_KEY_FILE !== undefined
  ) {
    diagnostic('hosted_guard', 1)
    process.exitCode = 1
    return
  }
  const previousUmask = process.umask(0o077)
  const root = mkdtempSync('/private/tmp/bybit-keychain-ci-')
  const chain = join(root, 'temporary.keychain-db')
  const pytestBase = join(root, 'pytest-base')
  let previousList: string[] | undefined
  let previousDefault: string | undefined
  let status = 1
  try {
    chmodSync(root, 0o700)
    mkdirSync(pytestBase, { mode: 0o700 })
    verify('private_base', (lstatSync(root).mode & 0o777) === 0o700 && (lstatSync(pytestBase).mode & 0o777) === 0o700)
    let storagePathAccepted = false
    try {
      storagePathAccepted = privateDirectory(pytestBase) === pytestBase
    } catch {
      /* Only the finite directory-guard result is reported. */
    }
    verify('storage_path_guard', storagePathAccepted)
    previousList = keychainList(checked('snapshot_search', ['list-keychains', '-d', 'user']))
    const defaults = keychainList(checked('snapshot_default', ['default-keychain', '-d', 'user']))
    verify('snapshot_valid', defaults.length === 1)
    previousDefault = defaults[0]!
    const password = randomBytes(24).toString('hex')
    checked('create', ['-i'], `create-keychain -p ${password} ${chain}\n`)
    verify('created_file', existsSync(chain) && lstatSync(chain).isFile())
    checked('unlock', ['-i'], `unlock-keychain -p ${password} ${chain}\n`)
    checked('settings', ['set-keychain-settings', '-lut', '7200', chain])
    checked('select_default', ['default-keychain', '-d', 'user', '-s', chain])
    checked('select_search', ['list-keychains', '-d', 'user', '-s', chain])
    verify(
      'selected_default',
      JSON.stringify(keychainList(checked('read_default', ['default-keychain', '-d', 'user']))) ===
        JSON.stringify([chain]),
    )
    verify(
      'selected_search',
      JSON.stringify(keychainList(checked('read_search', ['list-keychains', '-d', 'user']))) ===
        JSON.stringify([chain]),
    )

    // This separate service proves setup, and is removed before either product-master writer starts.
    const service = `bybit-quant.ci-setup-${randomBytes(8).toString('hex')}`
    const probe = randomBytes(32).toString('base64')
    checked('probe_add', ['-i'], `add-generic-password -s ${service} -a setup-only -w ${probe}\n`)
    const matches = (value: Buffer) => value.toString('utf8').replace(/\n$/u, '') === probe
    verify(
      'probe_default_read',
      matches(checked('probe_find', ['find-generic-password', '-s', service, '-a', 'setup-only', '-w'])),
    )
    verify(
      'probe_chain_read',
      matches(checked('probe_find_chain', ['find-generic-password', '-s', service, '-a', 'setup-only', '-w', chain])),
    )
    checked('probe_delete', ['delete-generic-password', '-s', service, '-a', 'setup-only', chain])
    const repo = resolve(dirname(fileURLToPath(import.meta.url)), '../../../..')
    const result = spawnSync(
      'uv',
      [
        'run',
        '--project',
        'python',
        '--locked',
        'pytest',
        '-q',
        '-s',
        '--tb=no',
        '--basetemp',
        pytestBase,
        'python/apps/quant-engine/tests/test_credential_store_interop.py',
      ],
      {
        cwd: repo,
        env: { ...process.env, BYBIT_QUANT_TEST_VAULT_BACKEND: 'hosted-keychain' },
        encoding: 'buffer',
        timeout: 180_000,
        maxBuffer: 1024 * 1024,
      },
    )
    // Neither pytest nor a child process can make arbitrary text/stderr reach the CI log.
    const { lines, complete } = credentialStages(result.stdout ?? Buffer.alloc(0))
    for (const line of lines) console.log(line)
    diagnostic('stage_coverage', complete ? 0 : 1)
    const rc = result.status ?? -1
    diagnostic('pytest', rc)
    status = rc === 0 && result.error === undefined && complete ? 0 : 1
  } catch {
    diagnostic('stage_failed', 1)
  } finally {
    let restored = true
    if (previousDefault !== undefined)
      restored = security('restore_default', ['default-keychain', '-d', 'user', '-s', previousDefault]).ok && restored
    if (previousList !== undefined)
      restored = security('restore_search', ['list-keychains', '-d', 'user', '-s', ...previousList]).ok && restored
    if (existsSync(chain)) restored = security('delete_chain', ['delete-keychain', chain]).ok && restored
    if (previousList !== undefined && previousDefault !== undefined) {
      try {
        const list = security('verify_restored_search', ['list-keychains', '-d', 'user'])
        const defaults = security('verify_restored_default', ['default-keychain', '-d', 'user'])
        restored =
          list.ok &&
          defaults.ok &&
          JSON.stringify(keychainList(list.stdout)) === JSON.stringify(previousList) &&
          JSON.stringify(keychainList(defaults.stdout)) === JSON.stringify([previousDefault]) &&
          restored
      } catch {
        restored = false
      }
    }
    rmSync(root, { recursive: true, force: true })
    restored = !existsSync(root) && restored
    diagnostic('cleanup', restored ? 0 : 1)
    process.umask(previousUmask)
    process.exitCode = restored ? status : 1
  }
}

if (process.argv[1] !== undefined && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    main()
  } catch {
    diagnostic('fixture_failed', 1)
    process.exitCode = 1
  }
}
