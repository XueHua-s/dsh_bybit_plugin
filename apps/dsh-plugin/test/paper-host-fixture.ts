import assert from 'node:assert/strict'
import { chmodSync, mkdtempSync, rmSync } from 'node:fs'
import { createServer } from 'node:http'
import { createServer as createUnixServer } from 'node:net'
import type { Socket } from 'node:net'
import { join } from 'node:path'
import { apply } from '../dist/index.js'
import { createPaperEngine } from '../dist/lib/engine-paper.js'
import { assertNativeOutput } from './native-tool-contract-check.ts'
import type { PaperCommand, PaperStatus, TradingBook } from '@bybit-quant/quant-api-client'
import type { PluginContext, ToolDefinition, ToolExecution } from '../src/host-runtime.ts'

// No inherited exchange/environment values or real credential paths enter this synthetic process.
process.env = {}
const directory = mkdtempSync(`${process.platform === 'darwin' ? '/private/tmp' : '/tmp'}/bqht-`)
chmodSync(directory, 0o700)
export const socketPath = join(directory, 's')
const capability = 'synthetic-host-only-capability-0123456789'
export const sessionId = 'paper-test'
const status: PaperStatus = {
  environment: 'internal_paper',
  synthetic: true,
  session_id: sessionId,
  state: 'idle',
  ready: false,
  native_process_alive: false,
  generation: 0,
  pending_reservations: 0,
}
export const command: PaperCommand = {
  environment: 'internal_paper',
  session_id: sessionId,
  command_id: 'cmd-original',
  native_client_order_id: 'native-original',
  state: 'accepted',
  cumulative_filled: '0',
}
const book: TradingBook = {
  environment: 'internal_paper',
  session_id: sessionId,
  generation: 1,
  capture_time_ms: 100,
  valuation_time_ms: null,
  reconciliation_revision: null,
  source: 'paper_durable',
  protected: true,
  equity_usdt: null,
  available_usdt: null,
  ledger_balance_usdt: '900',
  realized_pnl_usdt: '-100',
  unrealized_pnl_usdt: null,
  positions: [
    {
      symbol: 'BTCUSDT',
      side: 'buy',
      quantity: '0.001',
      average_entry_price: '100',
      mark_price: null,
      position_index: null,
    },
  ],
  orders: [],
}
export const fixture = {
  schema_version: '1' as const,
  fixture_id: 'bundle-a',
  bundle_digest: 'a'.repeat(64),
  observed_at_ns: 1,
  expires_at_ns: 2_000_000,
  candidates: [
    {
      symbol: 'ALPHA',
      snapshot_id: 'bundle-a:ALPHA:1',
      observed_at_ns: 1,
      expires_at_ns: 2_000_000,
      bid: '10',
      ask: '10.1',
      bid_size: '1',
      ask_size: '1',
      rules: {
        base_currency: 'ALPHA',
        price_increment: '0.1',
        size_increment: '0.01',
        min_quantity: '0.01',
        max_quantity: '100',
        min_notional: '1',
      },
      bars: [{ timestamp_ns: 1, open: '10', high: '10.1', low: '9.9', close: '10', volume: '1' }],
      selector_evidence: [
        {
          strategy_id: 'sma',
          version: '1.0.0',
          approval_ref: 'fixture-approval:sma',
          current_status: 'approved',
          validation_status: 'paper_passed',
          oos_score: 1,
          confidence: 0.8,
          expected_cost_bps: 1,
          evaluation_ref: 'fixture-evidence:sma',
          evaluated_at_ns: 1,
          expires_at_ns: 2_000_000,
          out_of_sample_samples: 30,
          supported_regimes: ['trend'],
          ready_signal: true,
          evidence_digest: 'b'.repeat(64),
          provenance: 'synthetic_fixture_only',
        },
      ],
    },
  ],
  correlations: [],
}
export const cycle = {
  schema_version: '1' as const,
  request_id: 'cycle-request',
  payload_digest: 'c'.repeat(64),
  decision_id: 'decision-1',
  status: 'filled' as const,
  reason: null,
  command_id: 'cmd-cycle',
  native_client_order_id: 'native-cycle',
}
let mode = 'normal'
let providerMode = 'normal'
export let providerCalls = 0
export let httpCalls = 0
export let mutations = 0
let lastPath: string | undefined
export let lastBody: Record<string, unknown> = {}
let arrived: (() => void) | undefined
const sockets = new Set<Socket>()
const captures: string[] = []
type Harness = { tools: Map<string, ToolDefinition>; routes: Map<string, Route>; close(): Promise<void> }
const hosts: Harness[] = []
export const engines: ReturnType<typeof createPaperEngine>[] = []
const http = createServer((request, response) => {
  httpCalls++
  assert.ok(
    request.headers.authorization === `Bearer ${capability}`,
    'HTTP receives only the private injected capability',
  )
  assert.equal(request.headers.origin, undefined)
  assert.equal(request.headers.cookie, undefined)
  assert.equal(request.headers['x-bapi-api-key'], undefined)
  const chunks: Buffer[] = []
  request.on('data', (chunk) => chunks.push(chunk))
  request.on('end', () => {
    lastPath = request.url
    if (request.method === 'POST') {
      mutations++
      const decoded: unknown = JSON.parse(Buffer.concat(chunks).toString())
      assert.ok(decoded !== null && typeof decoded === 'object' && !Array.isArray(decoded))
      lastBody = decoded as Record<string, unknown>
      assert.equal(lastBody.environment, 'internal_paper')
      assert.equal(lastBody.session_id, sessionId)
    }
    if (mode === 'hold') {
      arrived?.()
      return
    }
    if (mode === 'network') {
      request.socket.destroy()
      return
    }
    response.setHeader('content-type', 'application/json')
    if (['503', '404', '409', '422', '401', '403'].includes(mode)) {
      response.statusCode = Number(mode)
      response.end(JSON.stringify({ detail: 'service_unavailable' }))
      return
    }
    const isCommand = request.url?.includes('/commands') === true
    const isFixture = request.url?.includes('/fixtures/') === true
    const isCycle = request.url?.includes('/ai-cycles') === true
    const payload = request.url?.endsWith('/book')
      ? book
      : isFixture
        ? fixture
        : isCycle
          ? cycle
          : isCommand
            ? command
            : status
    let value: Record<string, unknown> = { ...payload }
    if (mode === 'wrong-session') value.session_id = 'another-session'
    if (mode === 'wrong-environment') value.environment = 'testnet'
    if (mode === 'missing-environment') delete value.environment
    if (mode === 'wrong-command') value.command_id = 'another-command'
    if (mode === 'secret-response') value[capability] = capability
    response.statusCode = (isCommand || isCycle) && request.method === 'POST' ? 202 : 200
    response.end(JSON.stringify(value))
  })
})
await new Promise<void>((resolve) => http.listen(0, '127.0.0.1', resolve))
const address = http.address()
assert.ok(address !== null && typeof address !== 'string')
export const origin = `http://127.0.0.1:${address.port}`
const broker = createUnixServer({ allowHalfOpen: true }, (socket) => {
  sockets.add(socket)
  socket.on('error', () => {})
  socket.on('close', () => sockets.delete(socket))
  const chunks: Buffer[] = []
  socket.on('data', (chunk) => chunks.push(chunk))
  socket.on('end', () => {
    providerCalls++
    assert.equal(
      Buffer.concat(chunks).toString(),
      JSON.stringify({ version: 1, environment: 'internal_paper', session_id: sessionId, origin }) + '\n',
    )
    if (providerMode === 'hold') {
      arrived?.()
      return
    }
    const answer = () =>
      socket.end(
        JSON.stringify({ version: 1, environment: 'internal_paper', session_id: sessionId, origin, capability }) + '\n',
      )
    if (providerMode === 'delay') {
      arrived?.()
      setTimeout(answer, 30)
    } else answer()
  })
})
await new Promise<void>((resolve) => broker.listen(socketPath, resolve))
chmodSync(socketPath, 0o600)

type Route = Parameters<Parameters<PluginContext['inject']>[1]>[0]['connection']['fetch'] extends {
  register(route: infer R): unknown
}
  ? R
  : never
export function harness(extra: Record<string, unknown> = {}, get?: PluginContext['get']): Harness {
  const tools = new Map<string, ToolDefinition>()
  const routes = new Map<string, Route>()
  const disposers: Array<() => void | Promise<void>> = []
  const effect: PluginContext['effect'] = (factory) => {
    const close = factory()
    if (close) disposers.push(close)
  }
  const ctx: PluginContext = {
    ...(get === undefined ? {} : { get }),
    tools: {
      register: (definition) => {
        tools.set(definition.name, definition)
      },
    },
    systemPrompt: { section: () => {} },
    effect,
    credentials: {
      resolve: async () => {
        throw new Error('native paper must not resolve exchange credentials')
      },
    },
    logger: () => ({
      info: (value) => captures.push(value),
      warn: (value) => captures.push(value),
      error: (value) => captures.push(value),
    }),
    inject: (_deps, callback) =>
      callback({
        effect,
        connection: {
          fetch: {
            register: (value) => {
              routes.set(value.path, value)
              return async () => {
                routes.delete(value.path)
              }
            },
          },
        },
      }),
  }
  apply(ctx, {
    paperBaseUrl: origin,
    paperSessionId: sessionId,
    paperCapabilitySocket: socketPath,
    paperControlEnabled: true,
    credentialsFile: join(directory, 'missing-credentials.json'),
    stateFile: join(directory, `state-${hosts.length}.json`),
    ...extra,
  })
  const host = {
    tools,
    routes,
    async close() {
      for (const close of disposers.toReversed()) await close()
    },
  }
  hosts.push(host)
  return host
}
export async function verifyTradingTools(host: Harness) {
  const args = { environment: 'internal_paper' }
  for (const [name, field, expected] of [
    ['quant_get_portfolio', 'ledger_balance_usdt', '900'],
    ['quant_get_positions', 'positions', book.positions],
    ['quant_get_orders', 'orders', book.orders],
  ] as const) {
    const result = await call(host, name, args)
    const data = result.data as Record<string, unknown>
    assert.equal(result.ok, true)
    assert.equal(data.session_id, sessionId)
    assert.equal(data.protected, true)
    assert.equal(data.valuation_time_ms, null)
    assert.deepEqual(data[field], expected)
    assert.equal(host.tools.get(name)?.isConcurrencySafe?.(), true)
  }
  assert.deepEqual(await call(host, 'quant_get_portfolio', { environment: 'testnet' }), {
    ok: false,
    code: 'testnet_observation_disabled',
  })
  assert.deepEqual(await call(harness({ env: 'demo' }), 'quant_get_portfolio', { environment: 'testnet' }), {
    ok: false,
    code: 'environment_mismatch',
  })
  assert.deepEqual(await call(host, 'quant_get_positions', { ...args, session_id: 'unbound' }), {
    ok: false,
    code: 'invalid_arguments',
  })
  const before = [providerCalls, httpCalls, mutations]
  const emergency = 'quant_emergency_stop'
  const agent = {}
  const controller = new AbortController()
  const exec: ToolExecution = { agent, callId: 'paper-control-test', signal: controller.signal }
  const requests: Array<Parameters<NonNullable<ReturnType<NonNullable<PluginContext['get']>>>['request']>[0]> = []
  let outcome: unknown
  let cancelDuringApproval = false
  const gated = harness({}, (name) => {
    assert.equal(name, 'approval')
    return {
      async request(input) {
        requests.push(input)
        if (cancelDuringApproval) controller.abort()
        if (outcome instanceof Error) throw outcome
        return outcome
      },
    }
  })
  const invoke = (name: string, execution = exec) => gated.tools.get(name)!.execute(args, execution)
  assert.deepEqual(await invoke(emergency, {}), { ok: false, code: 'approval_unavailable' })
  assert.equal(requests.length, 0)
  assert.deepEqual(await call(host, emergency), { ok: false, code: 'invalid_arguments' })
  for (const [answer, code] of [
    ['rejected', 'approval_rejected'],
    ['cancelled', 'approval_cancelled'],
    ['unavailable', 'approval_unavailable'],
    ['unknown', 'approval_unavailable'],
    [new Error('fixture_approval_failure'), 'approval_unavailable'],
  ] as const) {
    outcome = answer
    assert.deepEqual(await invoke(emergency), { ok: false, code })
  }
  assert.deepEqual([providerCalls, httpCalls, mutations], before)
  outcome = 'allowed-once'
  for (const [name, path] of [
    ['quant_start_paper_trading', 'start'],
    ['quant_stop_trading', 'stop'],
    [emergency, 'emergency-stop'],
  ] as const) {
    assert.deepEqual(await invoke(name), { ok: true, data: status })
    const request = requests.at(-1)
    assert.ok(request)
    assert.equal(request.agent, agent)
    assert.equal(request.callId, exec.callId)
    assert.equal(request.signal, exec.signal)
    assert.equal(request.toolName, name)
    assert.match(request.reason, /synthetic/)
    assert.equal(lastPath, '/api/v1/trading/' + path)
    assert.equal(gated.tools.get(name)?.isConcurrencySafe, undefined)
  }
  assert.equal(mutations, before[2]! + 3)
  mode = '503'
  try {
    assert.deepEqual(await invoke(emergency), {
      ok: false,
      code: 'outcome_uncertain',
      cause: 'unavailable',
      recovery: { action: 'query_status' },
    })
    assert.equal(mutations, before[2]! + 4)
  } finally {
    mode = 'normal'
  }
  cancelDuringApproval = true
  assert.deepEqual(await invoke(emergency), { ok: false, code: 'approval_cancelled' })
  assert.equal(mutations, before[2]! + 4)
}
export async function call(
  host: ReturnType<typeof harness>,
  name: string,
  args: Record<string, unknown> = {},
  signal?: AbortSignal,
) {
  const tool = host.tools.get(name)
  assert.ok(tool)
  const result = (await tool.execute(args, signal === undefined ? {} : { signal })) as Record<string, unknown>
  assertNativeOutput(tool, result)
  assert.ok(!JSON.stringify(result).includes(capability), 'Tool result must not expose capability content')
  return result
}
export function setMode(value: string): void {
  mode = value
}

export function setProviderMode(value: string): void {
  providerMode = value
}

export function nextArrival(): Promise<void> {
  return new Promise<void>((resolve) => {
    arrived = resolve
  })
}

export function outputIsRedacted(): boolean {
  return !captures.join('\n').includes(capability)
}

export async function closePaperFixture(): Promise<void> {
  for (const engine of engines) engine.close()
  for (const host of hosts) await host.close()
  for (const socket of sockets) socket.destroy()
  await new Promise<void>((resolve) => broker.close(() => resolve()))
  http.closeAllConnections()
  await new Promise<void>((resolve) => http.close(() => resolve()))
  rmSync(directory, { recursive: true, force: true })
}
