#!/usr/bin/env node
import { spawn, spawnSync } from 'node:child_process'
import { once } from 'node:events'
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'

const provider = 'local-research-eval'
const fixtures = {
  research: './fixtures/research-model-host-probe.ts',
  background: './fixtures/background-model-host-probe.ts',
  paper: './fixtures/paper-model-host-probe.ts',
}

type Suite = keyof typeof fixtures

function loopbackAddress(value: string): string {
  const url = new URL(value)
  if (
    url.protocol !== 'http:' ||
    url.hostname !== '127.0.0.1' ||
    url.port === '' ||
    url.username ||
    url.password ||
    url.search ||
    url.hash ||
    !['/v1', '/v1/'].includes(url.pathname)
  )
    throw new Error('invalid_loopback_model_endpoint')
  return `${url.origin}/v1`
}

function writeOverlay(path: string, endpoint: string, model: string, suite: Suite, python?: string): void {
  const fixture = fileURLToPath(new URL(fixtures[suite], import.meta.url))
  writeFileSync(
    path,
    [
      '- id: llm-pi-ai',
      '  config:',
      '    providers:',
      `      ${provider}:`,
      '        api: openai-completions',
      '        apiKeyEnv: BQ_EVAL_MODEL_AUTH',
      `        baseURL: ${JSON.stringify(endpoint)}`,
      '        models:',
      `          - id: ${JSON.stringify(model)}`,
      `            contextWindow: ${suite === 'research' ? 8_192 : 16_384}`,
      '            maxTokens: 1600',
      '- id: agent-default-model',
      '  config:',
      `    provider: ${provider}`,
      `    model: ${JSON.stringify(model)}`,
      '- insert:',
      '    - id: research-model-eval-probe',
      `      name: ${JSON.stringify(fixture)}`,
      `      config: ${JSON.stringify({ model, endpoint, ...(suite === 'paper' ? { python } : {}) })}`,
      '',
    ].join('\n'),
    { mode: 0o600 },
  )
}

async function boot(dsh: string, home: string, patch: string, env: NodeJS.ProcessEnv, timeoutMs: number) {
  const result = join(home, 'model-eval-receipt.json')
  const child = spawn(dsh, ['--profile', 'sdk', '--patch', patch], { cwd: home, env })
  const exited = once(child, 'close')
  let stdout = ''
  child.stdout.setEncoding('utf8').on('data', (chunk: string) => {
    stdout = (stdout + chunk).slice(-8_192)
  })
  child.stderr.resume()
  child.stdin.on('error', () => {
    /* The exit status confirms shutdown. */
  })
  try {
    const deadline = Date.now() + timeoutMs
    while (!existsSync(result) && child.exitCode === null && child.signalCode === null && Date.now() < deadline) {
      await Promise.race([exited, delay(100)])
    }
    if (!existsSync(result)) throw new Error('dsh_model_eval_receipt_unavailable')
    const raw: unknown = JSON.parse(readFileSync(result, 'utf8'))
    if (typeof raw !== 'object' || raw === null || !('ok' in raw)) throw new Error('dsh_model_eval_receipt_invalid')
    child.stdin.write('{"jsonrpc":"2.0","id":1,"method":"shutdown"}\n')
    const [code] = await Promise.race([exited, delay(8_000, ['timeout'], { ref: false })])
    if (code !== 0 || !stdout.split('\n').some(acknowledgedShutdown)) throw new Error('dsh_model_eval_shutdown_failed')
    return raw
  } finally {
    if (child.exitCode === null && child.signalCode === null) child.kill('SIGKILL')
    await exited
  }
}

function acknowledgedShutdown(line: string): boolean {
  try {
    const value = JSON.parse(line) as { id?: number; result?: unknown }
    return value.id === 1 && value.result !== undefined
  } catch {
    return false
  }
}

async function main() {
  const { values } = parseArgs({
    options: {
      endpoint: { type: 'string' },
      model: { type: 'string' },
      receipt: { type: 'string' },
      'model-sha256': { type: 'string' },
      'inference-release': { type: 'string' },
      'paper-python': { type: 'string' },
      suite: { type: 'string', default: 'research' },
    },
  })
  const model = values.model
  const digest = values['model-sha256']
  const inferenceRelease = values['inference-release']
  const suite = values.suite
  if (
    model === undefined ||
    !/^[\w./:-]{1,96}$/u.test(model) ||
    values.endpoint === undefined ||
    (suite !== 'research' && suite !== 'background' && suite !== 'paper') ||
    (suite === 'paper' && !values['paper-python']?.startsWith('/')) ||
    (digest !== undefined && !/^[a-f0-9]{64}$/u.test(digest)) ||
    (inferenceRelease !== undefined && !/^[\w.-]{1,40}$/u.test(inferenceRelease))
  )
    throw new Error('invalid_eval_arguments')
  const endpoint = loopbackAddress(values.endpoint)
  const installed = '/Applications/DeepSeek Harness.app/Contents/Resources/runtime/cli/bin/dsh'
  const dsh = process.env.DSH_BIN ?? (existsSync(installed) ? installed : 'dsh')
  const home = mkdtempSync(join(tmpdir(), 'bybit-dsh-research-model-'))
  const overlay = join(home, 'eval.patch.yml')
  const env = {
    PATH: process.env.PATH,
    HOME: home,
    DSH_HOME: home,
    DSH_PERMISSION_MODE: 'read-only',
    BYBIT_RESEARCH_EVAL_HOME: home,
    BQ_EVAL_MODEL_AUTH: 'local-fixture-placeholder',
  }
  try {
    const version = spawnSync(dsh, ['--version'], { cwd: home, env, encoding: 'utf8', timeout: 12_000 })
    const dshVersion = version.stdout?.trim()
    if (version.status !== 0 || !dshVersion || !/^\d+\.\d+\.\d+(?:-[\w.]+)?$/u.test(dshVersion)) {
      throw new Error('dsh_eval_binary_unavailable')
    }
    writeOverlay(overlay, endpoint, model, suite, values['paper-python'])
    const result = await boot(dsh, home, overlay, env, suite === 'research' ? 600_000 : 1_200_000)
    const receipt = JSON.stringify({
      ...result,
      dshVersion,
      ...(digest === undefined ? {} : { operatorVerifiedModelSha256: digest }),
      ...(inferenceRelease === undefined ? {} : { inferenceRelease }),
    })
    if (values.receipt !== undefined) writeFileSync(values.receipt, `${receipt}\n`, { flag: 'wx', mode: 0o600 })
    process.stdout.write(`${receipt}\n`)
    if (result.ok !== true) process.exitCode = 'cases' in result ? 1 : 2
  } finally {
    rmSync(home, { recursive: true, force: true })
  }
}

try {
  await main()
} catch (error: unknown) {
  const message =
    error instanceof Error && /^[a-z][a-z_]{1,80}$/u.test(error.message) ? error.message : 'research_eval_failed'
  process.stderr.write(`${message}\n`)
  process.exitCode = 2
}
