import { spawn, spawnSync } from 'node:child_process'
import type { ChildProcess } from 'node:child_process'
import { chmodSync, existsSync, mkdtempSync, realpathSync, rmSync } from 'node:fs'
import { createConnection, createServer } from 'node:net'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { setTimeout as delay } from 'node:timers/promises'
import { createQuantApiClient } from '@bybit-quant/quant-api-client'
import type { PaperAiCycleReceipt, PaperCommand, PaperResult, PaperStatus } from '@bybit-quant/quant-api-client'
import { apply } from '../../dist/index.js'
import { createPaperCapabilityProvider } from '../../dist/lib/paper-capability.js'
import type { PluginContext, ToolDefinition } from '../../src/host-runtime.ts'

// Only trusted fixed fixtures run in Python. No user environment, profile, database or exchange is used.
process.env = {}
const root = resolve(dirname(fileURLToPath(import.meta.url)), '../../../..')
export const python = join(root, 'python/.venv/bin/python')
const directory = mkdtempSync(join(realpathSync(process.platform === 'darwin' ? '/private/tmp' : '/tmp'), 'bqe-'))
chmodSync(directory, 0o700)
export const database = join(directory, 'paper.sqlite')
export const socketPath = join(directory, 's')
export const sessionId = 'dsh-process-fixture'
const environment = { PATH: `${dirname(python)}:/usr/bin:/bin`, LANG: 'C.UTF-8' }
const privateOutput: Buffer[] = []
export const capabilities = new Set<string>()
const hosts: Host[] = []
export const services: Service[] = []
export const providers: ReturnType<typeof createPaperCapabilityProvider>[] = []
export const clients: ReturnType<typeof createQuantApiClient>[] = []
export const originalFetch = globalThis.fetch
export let origin = ''
type Identity = { pid: number; created: number; role: 'native' | 'tracker' }
type Exit = { code: number | null; signal: NodeJS.Signals | null }
type Service = { child: ChildProcess; exit: Promise<Exit>; children: Identity[] }
export type AiHarness = {
  releaseCreation(): void
  creations(): number
  completion: Promise<Record<string, unknown>>
  run?: (cycleId: string) => Promise<Record<string, unknown>>
  queryCycle?: (requestId: string) => Promise<PaperAiCycleReceipt>
}
export type Host = {
  stateFile: string
  call(name: string, args?: Record<string, unknown>): Promise<Record<string, unknown>>
  close(): Promise<void>
}

export class VerificationFailure extends Error {}
export function check(value: unknown, message: string): asserts value {
  if (!value) throw new VerificationFailure(message)
}
function undisclosed(value: string | Buffer): boolean {
  return [...capabilities].every((capability) => !value.includes(capability))
}
export function pythonFixture(arguments_: string[]): string {
  const result = spawnSync(python, arguments_, {
    cwd: directory,
    env: environment,
    encoding: 'utf8',
    timeout: 5000,
    maxBuffer: 1048576,
  })
  privateOutput.push(Buffer.from(result.stdout ?? ''), Buffer.from(result.stderr ?? ''))
  check(result.status === 0 && result.error === undefined, 'trusted_fixture_failed')
  return result.stdout
}
export async function bounded<T>(promise: Promise<T>, milliseconds: number, message: string): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined
  try {
    return await Promise.race([
      promise,
      new Promise<never>((_, reject) => {
        timer = setTimeout(() => reject(new Error(message)), milliseconds)
      }),
    ])
  } finally {
    clearTimeout(timer)
  }
}
export function object(value: unknown): Record<string, unknown> {
  check(value !== null && typeof value === 'object' && !Array.isArray(value), 'expected_object')
  return value as Record<string, unknown>
}
export function decode(value: string): unknown {
  return JSON.parse(value) as unknown
}
export function hostData<T extends PaperStatus | PaperCommand>(result: Record<string, unknown>): T {
  check(
    result.ok === true &&
      result.environment === 'internal_paper' &&
      result.synthetic === true &&
      result.source === 'quant-engine-paper' &&
      result.configured === true,
    'scoped_host_success_required',
  )
  const data = object(result.data)
  check(data.session_id === sessionId && data.environment === 'internal_paper', 'host_session_binding')
  return data as T
}
export function sdkData<T>(result: PaperResult<T>): T {
  check(result.ok, 'sdk_success_required')
  return result.data
}
function capture(value: string): void {
  privateOutput.push(Buffer.from(value))
}

export function host(config: Record<string, unknown> = {}, aiHarness?: AiHarness): Host {
  const stateFile =
    typeof config.stateFile === 'string' ? config.stateFile : join(directory, `host-${hosts.length}.json`)
  const tools = new Map<string, ToolDefinition>()
  const disposers: Array<() => void | Promise<void>> = []
  let releaseCreation!: () => void
  const creation = new Promise<void>((resolve) => {
    releaseCreation = resolve
  })
  let completeCycle!: (value: Record<string, unknown>) => void
  let creations = 0
  const completion = new Promise<Record<string, unknown>>((resolve) => {
    completeCycle = resolve
  })
  if (aiHarness !== undefined) {
    aiHarness.releaseCreation = releaseCreation
    aiHarness.creations = () => creations
    aiHarness.completion = completion
    aiHarness.run = async (cycleId) => {
      const execute = async (name: string, args: Record<string, unknown> = {}) => {
        const definition = tools.get(name)
        check(definition !== undefined, `ai_tool_missing:${name}`)
        return object(await definition.execute(args, {}))
      }
      const deadline = performance.now() + 12_000
      while (true) {
        const status = await execute('quant_get_paper_status')
        const data = status.ok === true ? object(status.data) : undefined
        if (data?.state === 'running') break
        check(performance.now() < deadline, 'ai_paper_running_deadline')
        await delay(30)
      }
      const discovered = await execute('quant_brief')
      check(discovered.brief === null, 'ai_discovery_must_be_brief_free')
      const universe = object(discovered.candidateUniverse)
      check(
        universe.status === 'fresh' && universe.category === 'linear' && universe.eligibleCount === 1,
        'ai_fixture_universe_required',
      )
      const candidates = universe.candidates
      check(Array.isArray(candidates) && candidates.length === 1, 'ai_fixture_candidate_count')
      const candidate = object(candidates[0])
      check(candidate.symbol === 'BTCUSDT', 'ai_fixture_candidate_symbol')
      const detailed = await execute('quant_brief', { symbols: ['BTCUSDT'] })
      const selected = detailed.selectedCandidates
      check(Array.isArray(selected) && selected.length === 1, 'ai_selected_candidate_required')
      const selectedCandidate = object(selected[0])
      check(selectedCandidate.symbol === 'BTCUSDT', 'ai_selected_symbol_required')
      const evidenceValues = selectedCandidate.selector_evidence
      check(Array.isArray(evidenceValues) && evidenceValues.length > 0, 'ai_selector_evidence_required')
      const evidence = object(evidenceValues[0])
      const decision = await execute('quant_decide_background', {
        cycleId,
        symbol: 'BTCUSDT',
        action: 'long',
        strategyId: evidence.strategy_id,
        strategyVersion: evidence.version,
        evidenceDigest: evidence.evidence_digest,
        targetExposure: 0.1,
      })
      completeCycle(decision)
      return decision
    }
  }
  const effect: PluginContext['effect'] = (factory) => {
    const dispose = factory()
    if (dispose) disposers.push(dispose)
  }
  const ctx: PluginContext = {
    tools: {
      register: (definition) => {
        tools.set(definition.name, definition)
      },
    },
    effect,
    systemPrompt: { section: () => {} },
    credentials: {
      resolve: async () => {
        throw new Error('exchange_credentials_forbidden')
      },
    },
    logger: () => ({ info: capture, warn: capture, error: capture }),
    inject: (_dependencies, callback) =>
      callback({
        effect,
        connection: { fetch: { register: () => async () => {} } },
        ...(aiHarness === undefined
          ? {}
          : {
              agents: {
                create: async (options: {
                  sessionId: string
                  setup(context: {
                    tools: { restrict(filter: { allow: readonly string[] }): unknown }
                    systemPrompt: { section(section: { name: string; order: number; text: string }): unknown }
                  }): void
                }) => {
                  creations += 1
                  options.setup({ tools: { restrict: () => {} }, systemPrompt: { section: () => {} } })
                  await creation
                  let idleResolve!: () => void
                  const idle = new Promise<void>((resolve) => {
                    idleResolve = resolve
                  })
                  let started = false
                  const agent = {
                    followup: () => {
                      if (started) return
                      started = true
                      void aiHarness.run?.(options.sessionId).then(idleResolve, (error) => {
                        completeCycle({ ok: false, code: error instanceof Error ? error.message : 'ai_cycle_failed' })
                        idleResolve()
                      })
                    },
                    cancel: () => {
                      idleResolve()
                    },
                    whenIdle: () => idle,
                  }
                  return {
                    agent,
                    dispose: async () => {
                      idleResolve()
                    },
                  }
                },
              },
              agentDefaultModel: { currentSelection: () => ({ provider: 'paper-test', model: 'paper-test-model' }) },
            }),
      }),
  }
  apply(ctx, {
    ...config,
    paperBaseUrl: origin,
    paperSessionId: sessionId,
    paperCapabilitySocket: socketPath,
    paperControlEnabled: true,
    aiEnabled: true,
    aiBackgroundEnvironment: 'internal_paper',
    aiBackgroundLoopEnabled: aiHarness !== undefined,
    paperFixtureId: 'builtin-synthetic',
    credentialsFile: join(directory, 'nonexistent-credentials.json'),
    stateFile,
  })
  let closed = false
  const value: Host = {
    stateFile,
    async call(name, arguments_ = {}) {
      check(!closed, 'test_host_closed')
      const tool = tools.get(name)
      check(tool, 'paper_tool_missing')
      const result = object(await tool.execute(arguments_, {}))
      const serialized = JSON.stringify(result)
      capture(serialized)
      check(undisclosed(serialized), 'tool_capability_disclosure')
      return result
    },
    async close() {
      if (closed) return
      closed = true
      for (const dispose of disposers.toReversed()) await dispose()
    },
  }
  hosts.push(value)
  return value
}

async function freePort(): Promise<number> {
  const listener = createServer()
  await new Promise<void>((accept, reject) => {
    listener.once('error', reject)
    listener.listen(0, '127.0.0.1', accept)
  })
  const address = listener.address()
  check(address !== null && typeof address !== 'string', 'temporary_port_required')
  await new Promise<void>((accept, reject) => listener.close((error) => (error ? reject(error) : accept())))
  return address.port
}
async function listenerClosed(): Promise<void> {
  const connected = await new Promise<boolean>((accept) => {
    const peer = createConnection({ host: '127.0.0.1', port: Number(new URL(origin).port) })
    const finish = (open: boolean) => {
      peer.destroy()
      accept(open)
    }
    peer.once('connect', () => finish(true))
    peer.once('error', () => finish(false))
    peer.setTimeout(500, () => finish(true))
  })
  check(!connected, 'http_listener_not_closed')
}
export async function startService(
  config: Record<string, unknown> = {},
  aiHarness?: AiHarness,
): Promise<{ service: Service; host: Host }> {
  const port = await freePort()
  origin = `http://127.0.0.1:${port}`
  const child = spawn(
    python,
    [
      '-m',
      'quant_engine.paper_bootstrap',
      '--database',
      database,
      '--session',
      sessionId,
      '--host',
      '127.0.0.1',
      '--port',
      String(port),
      '--capability-socket',
      socketPath,
    ],
    { cwd: directory, env: environment, stdio: ['ignore', 'pipe', 'pipe'] },
  )
  child.stdout?.on('data', (chunk: Buffer) => privateOutput.push(chunk))
  child.stderr?.on('data', (chunk: Buffer) => privateOutput.push(chunk))
  let spawnError = false
  child.once('error', () => {
    spawnError = true
  })
  const service: Service = {
    child,
    children: [],
    exit: new Promise<Exit>((accept) => child.once('close', (code, signal) => accept({ code, signal }))),
  }
  services.push(service)
  const value = host(config, aiHarness)
  const deadline = performance.now() + 12000
  while (true) {
    check(!spawnError && child.exitCode === null && child.signalCode === null, 'paper_cli_exited_before_ready')
    const status = await value.call('quant_get_paper_status')
    if (status.ok === true) {
      const observer = createPaperCapabilityProvider({ origin, sessionId, socketPath })
      providers.push(observer)
      capabilities.add(await observer.resolve())
      if (aiHarness !== undefined) {
        const queryClient = createQuantApiClient({
          baseUrl: origin,
          timeoutMs: 5000,
          serviceCapability: () => observer.resolve(),
        })
        clients.push(queryClient)
        aiHarness.queryCycle = async (requestId) => {
          const result = await queryClient.paper.cycleRequest(requestId)
          check(result.ok, 'ai_cycle_query_failed')
          return result.data
        }
      }
      break
    }
    check(performance.now() < deadline, 'paper_cli_startup_deadline')
    await delay(30)
  }
  return { service, host: value }
}

// psutil's creation time disambiguates PID reuse. Only an exact unflagged stdlib tracker gets relaxed exit semantics.
export function captureChildren(service: Service): Identity[] {
  check(service.child.pid !== undefined, 'service_pid_missing')
  const value = decode(
    pythonFixture([
      '-c',
      `import json,psutil,re,sys
result=[]
for child in psutil.Process(int(sys.argv[1])).children(recursive=True):
    args=child.cmdline()
    tracker=len(args)==3 and args[:2]==[sys.executable,'-c'] and re.fullmatch(r'from multiprocessing\\.resource_tracker import main;main\\([0-9]+\\)',args[2]) is not None
    result.append({'pid':child.pid,'created':child.create_time(),'role':'tracker' if tracker else 'native'})
print(json.dumps(result))`,
      String(service.child.pid),
    ]),
  )
  check(Array.isArray(value), 'child_observation_invalid')
  const identities = value.map((item) => {
    const row = object(item)
    check(
      typeof row.pid === 'number' &&
        Number.isInteger(row.pid) &&
        row.pid > 0 &&
        typeof row.created === 'number' &&
        (row.role === 'native' || row.role === 'tracker'),
      'child_identity_invalid',
    )
    return { pid: row.pid, created: row.created, role: row.role } as Identity
  })
  check(
    identities.some((item) => item.role === 'native') && identities.some((item) => item.role === 'tracker'),
    'native_and_tracker_must_be_observed',
  )
  service.children = identities
  return identities
}
function childStates(identities: Identity[], kill = false): Array<{ role: string; state: string }> {
  const value = decode(
    pythonFixture([
      '-c',
      `import json,psutil,sys
result=[]
for row in json.loads(sys.argv[1]):
    state='gone'
    try:
        child=psutil.Process(row['pid'])
        if child.create_time()==row['created']:
            if sys.argv[2]=='kill': child.kill()
            state=child.status()
    except psutil.NoSuchProcess: pass
    result.append({'role':row['role'],'state':state})
print(json.dumps(result))`,
      JSON.stringify(identities),
      kill ? 'kill' : 'observe',
    ]),
  )
  check(Array.isArray(value), 'child_state_invalid')
  return value.map((item) => {
    const row = object(item)
    check(typeof row.role === 'string' && typeof row.state === 'string', 'child_state_invalid')
    return { role: row.role, state: row.state }
  })
}
export function nativeReaped(service: Service): void {
  check(
    childStates(service.children.filter((item) => item.role === 'native')).every((item) => item.state === 'gone'),
    'native_not_reaped',
  )
}
export async function terminate(service: Service): Promise<void> {
  if (service.child.exitCode === null && service.child.signalCode === null) service.child.kill('SIGTERM')
  const exit = await bounded(service.exit, 12000, 'paper_cli_shutdown_deadline')
  check(exit.code === 0 || exit.signal === 'SIGTERM', 'paper_cli_shutdown_failed')
  nativeReaped(service)
  const deadline = performance.now() + 3000
  while (
    childStates(service.children.filter((item) => item.role === 'tracker')).some(
      (item) => !['gone', 'zombie'].includes(item.state),
    )
  ) {
    check(performance.now() < deadline, 'resource_tracker_shutdown_deadline')
    await delay(10)
  }
  check(!existsSync(socketPath), 'unix_listener_not_removed')
  await listenerClosed()
}

export function outputIsRedacted(): boolean {
  return privateOutput.every(undisclosed)
}

export async function closeProcessFixture(passed: boolean): Promise<void> {
  for (const client of clients) client.close()
  for (const provider of providers) provider.close()
  for (const value of hosts) await value.close()
  for (const service of services) {
    if (service.child.exitCode === null && service.child.signalCode === null) {
      service.child.kill('SIGTERM')
      try {
        await bounded(service.exit, 12000, 'failure_cleanup_deadline')
      } catch {
        service.child.kill('SIGKILL')
        await bounded(service.exit, 3000, 'failure_cleanup_kill_deadline')
        process.exitCode = 1
      }
    }
    if (!passed && service.children.length) childStates(service.children, true)
  }
  globalThis.fetch = originalFetch
  rmSync(directory, { recursive: true, force: true })
}
