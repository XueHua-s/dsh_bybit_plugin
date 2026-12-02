import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { spawnSync } from 'node:child_process'
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { delimiter, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { runAlgorithmSandbox, SANDBOX_IMAGE } from '../src/lib/sandbox.ts'

const directory = await mkdtemp(join(tmpdir(), 'bq-sandbox-commands-'))
const pathBefore = process.env.PATH
const mode = join(directory, 'mode')
const calls = join(directory, 'calls')
const code = 'export default () => ({ value: 42 })'
const sandboxCli = fileURLToPath(new URL('../dist/cli/run-research-sandbox.js', import.meta.url))

try {
  await writeFile(
    join(directory, 'docker'),
    `#!/bin/sh
directory="\${0%/*}"
mode=$(cat "$directory/mode")
printf '%s\\n' "$1" >> "$directory/calls"
case "$1:$mode" in
  create:create-timeout|create:late-create|rm:cleanup-timeout) exec /bin/sleep 60 ;;
  create:*) printf 'created\\n' ;;
  rm:late-create)
    printf 'Error response from daemon: No such container: %s' "$3" >&2
    exit 1 ;;
  start:closed-input)
    exec 0<&-
    printf 'fixture stopped reading input' >&2
    exit 125 ;;
  start:*)
    source=$(cat)
    case "$source" in *'export default'*) ;; *) exit 1 ;; esac
    if [ "$mode" = start-timeout ]; then exec /bin/sleep 60; fi
    printf '%s' '{"value":42}' ;;
esac
`,
    { mode: 0o700 },
  )
  process.env.PATH = `${directory}${delimiter}${pathBefore ?? ''}`

  const run = async (behavior: string, { source = code, timeoutMs = 10_000 } = {}) => {
    await writeFile(mode, behavior)
    await writeFile(calls, '')
    const result = await runAlgorithmSandbox({ code: source, timeoutMs })
    return { result, commands: (await readFile(calls, 'utf8')).trim().split('\n') }
  }

  const success = await run('success')
  assert.equal(success.result.ok, true, success.result.error)
  assert.deepEqual(success.commands, ['create', 'start', 'rm'])
  assert.deepEqual(success.result, { ok: true, output: '{"value":42}', timedOut: false, cleanupConfirmed: true })

  const beforeCreation = await run('create-timeout', { timeoutMs: 2500 })
  assert.deepEqual(beforeCreation.commands, ['create', 'rm'])
  assert.equal(beforeCreation.result.timedOut, true)
  assert.equal(beforeCreation.result.cleanupConfirmed, true)
  assert.equal(beforeCreation.result.ok, false)

  const lateCreation = await run('late-create', { timeoutMs: 2500 })
  assert.deepEqual(lateCreation.commands, ['create', 'rm'])
  assert.equal(lateCreation.result.timedOut, true)
  assert.equal(lateCreation.result.cleanupConfirmed, false)
  assert.equal(lateCreation.result.ok, false)

  const whileRunning = await run('start-timeout', { timeoutMs: 2500 })
  assert.deepEqual(whileRunning.commands, ['create', 'start', 'rm'])
  assert.equal(whileRunning.result.timedOut, true)
  assert.equal(whileRunning.result.cleanupConfirmed, true)
  assert.equal(whileRunning.result.ok, false)

  const pipe = await run('closed-input', { source: code.padEnd(195_000, ' ') })
  assert.deepEqual(pipe.commands, ['create', 'start', 'rm'])
  assert.equal(pipe.result.ok, false)
  assert.equal(pipe.result.timedOut, false)

  const beforeCleanup = performance.now()
  const cleanup = await run('cleanup-timeout')
  assert.ok(performance.now() - beforeCleanup < 5000)
  assert.deepEqual(cleanup.commands, ['create', 'start', 'rm'])
  assert.equal(cleanup.result.cleanupConfirmed, false)
  assert.equal(cleanup.result.ok, false)

  const candidate = join(directory, 'candidate.mjs')
  await writeFile(candidate, code)
  await writeFile(mode, 'success')
  const receipt = spawnSync(process.execPath, [sandboxCli, candidate], { encoding: 'utf8', timeout: 10000 })
  assert.equal(receipt.status, 0, receipt.stderr)
  assert.deepEqual(JSON.parse(receipt.stdout), {
    kind: 'research_sandbox_receipt',
    trust: 'untrusted_research_output',
    source_sha256: createHash('sha256').update(code).digest('hex'),
    image: SANDBOX_IMAGE,
    ok: true,
    timed_out: false,
    cleanup_confirmed: true,
    output: '{"value":42}',
  })
  console.log('ok sandbox creation, bounded execution, interrupted input and cleanup')
} finally {
  if (pathBefore === undefined) delete process.env.PATH
  else process.env.PATH = pathBefore
  await rm(directory, { recursive: true, force: true })
}
