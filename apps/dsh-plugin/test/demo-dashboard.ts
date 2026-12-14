import assert from 'node:assert/strict'
import { createServer as httpServer } from 'node:http'
import { createServer as unixServer } from 'node:net'
import { chmodSync, mkdtempSync, realpathSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { once } from 'node:events'
import { apply } from '../dist/index.js'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.ts'

const home = realpathSync(mkdtempSync(join(tmpdir(), 'bqdash-')))
chmodSync(home, 0o700)
const session = 'demo-dashboard-fixture'
const observation = 'synthetic-demo-observation-capability'
const control = 'synthetic-demo-control-capability'
const paper = 'synthetic-independent-paper-capability'
let statusEntry: unknown = {
  control_enabled: true,
  cancellation_enabled: false,
  mode: 'open',
  frozen: false,
  revision: 0,
  managed_pending: 2,
  outside_native_scope: 1,
  other_open_orders: null,
  latest_cancel_outcome: null,
  latest_cancel_reasons: [],
}
let riskEnvironment = 'demo'
let paperReads = 0
let approvals = 0
let outcome: 'allowed-once' | 'rejected' | 'cancelled' = 'allowed-once'
let cancelApproval: (() => void) | undefined
const dispatched: Array<Record<string, unknown>> = []
const journal = new Map<string, Record<string, unknown>>()
const requests: string[] = []
const http = httpServer(async (request, response) => {
  const url = new URL(request.url ?? '/', 'http://localhost')
  requests.push(`${request.method} ${url.pathname}`)
  const send = (value: unknown, status = 200) => {
    response.writeHead(status, { 'content-type': 'application/json' })
    response.end(JSON.stringify(value))
  }
  if (request.headers.authorization === `Bearer ${paper}`) {
    paperReads++
    send({ detail: 'paper deliberately unavailable' }, 503)
    return
  }
  const writing = request.method === 'POST'
  if (request.headers.authorization !== `Bearer ${writing ? control : observation}`) {
    send({ detail: 'forbidden' }, 403)
    return
  }
  if (writing && url.pathname === '/api/v1/demo/entry-control') {
    const chunks: Buffer[] = []
    for await (const chunk of request) chunks.push(Buffer.from(chunk))
    const body = JSON.parse(Buffer.concat(chunks).toString()) as Record<string, unknown>
    dispatched.push(body)
    const id = String(body.request_id)
    if (!journal.has(id))
      journal.set(id, {
        ...body,
        applied_revision: journal.size + 1,
        entry_revision: journal.size + 1,
        entry_mode: body.action,
      })
    send(journal.get(id))
    return
  }
  if (url.pathname === '/api/v1/demo/status') {
    send({
      environment: 'demo',
      session_id: session,
      protected: true,
      generation: 1,
      private_stream_healthy: true,
      queued_events: 0,
      ready: true,
      reconciliation_complete: true,
      reconciliation_failed: false,
      reconciliation_latency_ms: 2,
      reconciliation_revision: 1,
      reconnects: 0,
      ...(url.searchParams.get('include_entry_control') === 'true' ? { entry_control: statusEntry } : {}),
    })
    return
  }
  if (url.pathname === '/api/v1/demo/risk') {
    send({
      environment: riskEnvironment,
      session_id: session,
      generation: 1,
      protected: true,
      protection_reason: 'demo_observation_only',
      capture_time_ms: Date.now(),
      valuation_time_ms: null,
      reconciliation_revision: 1,
      reconciliation_complete: false,
      limits: null,
      exposure: null,
      events: [],
    })
    return
  }
  if (url.pathname === '/api/v1/demo/venue-history') {
    const start = Number(url.searchParams.get('start_ms'))
    const end = Number(url.searchParams.get('end_ms'))
    send({
      environment: 'demo',
      session_id: session,
      source: 'bybit_history',
      kind: url.searchParams.get('kind'),
      start_ms: start,
      end_ms: end,
      next_page: url.searchParams.has('page') ? null : 'a'.repeat(32),
      window_limit_reached: false,
      rows: [
        {
          order_id: 'demo-history-order',
          symbol: 'BTCUSDT',
          side: 'Buy',
          time_ms: start + 1,
          quantity: '0.01',
          price: '100',
          filled_quantity: '0',
          status: 'Cancelled',
        },
      ],
    })
    return
  }
  send({ detail: 'not found' }, 404)
})
http.listen(0, '127.0.0.1')
await once(http, 'listening')
const address = http.address()
assert.ok(address && typeof address === 'object')
const origin = `http://127.0.0.1:${address.port}`
const brokers: ReturnType<typeof unixServer>[] = []
async function broker(file: string, environment: 'demo' | 'internal_paper', capability: string) {
  const path = join(home, file)
  const server = unixServer({ allowHalfOpen: true }, (socket) => {
    let input = ''
    socket.on('data', (chunk) => {
      input += chunk.toString()
    })
    socket.on('end', () => {
      assert.deepEqual(JSON.parse(input), { version: 1, environment, session_id: session, origin })
      socket.end(JSON.stringify({ version: 1, environment, session_id: session, origin, capability }) + '\n')
    })
  })
  server.listen(path)
  await once(server, 'listening')
  chmodSync(path, 0o600)
  brokers.push(server)
  return path
}
const observePath = await broker('observe.sock', 'demo', observation)
const controlPath = await broker('control.sock', 'demo', control)
const paperPath = await broker('paper.sock', 'internal_paper', paper)
const originalFetch = globalThis.fetch
globalThis.fetch = (input, init) => {
  const request = new Request(input, init)
  assert.equal(new URL(request.url).origin, origin, 'no external account or exchange request')
  return originalFetch(request)
}
const cleanups: Array<() => void | Promise<void>> = []
const tools = new Map<string, ToolDefinition>()
const routes = new Map<string, (request: Request) => Response | Promise<Response>>()
function mount(config: Record<string, unknown>) {
  const context: PluginContext = {
    credentials: {
      resolve: async () => {
        throw new Error('no private credential lookup')
      },
    },
    systemPrompt: { section() {} },
    tools: {
      register(value) {
        tools.set(value.name, value)
      },
    },
    effect(factory) {
      const stop = factory()
      if (typeof stop === 'function') cleanups.unshift(stop)
    },
    get() {
      return {
        async request(input) {
          assert.ok(input.agent && input.callId)
          approvals++
          cancelApproval?.()
          return outcome
        },
      }
    },
    inject(dependencies, callback) {
      if (!dependencies.includes('webServer')) return
      callback({
        effect: context.effect,
        connection: {
          fetch: {
            register(route) {
              routes.set(route.path, route.fetch)
            },
          },
        },
      })
    },
  }
  apply(context, {
    env: 'demo',
    aiEnabled: false,
    stateFile: join(home, `${config.env ?? 'demo'}-fixture-state.json`),
    apiKeyEnv: 'UNUSED_DASHBOARD_TEST_KEY',
    apiSecretEnv: 'UNUSED_DASHBOARD_TEST_SECRET',
    credentialsFile: join(home, `${config.env ?? 'demo'}-nonexistent-credentials.json`),
    paperBaseUrl: origin,
    paperSessionId: session,
    paperCapabilitySocket: paperPath,
    ...config,
  })
}
async function dispose() {
  for (const close of cleanups.splice(0)) await close()
  tools.clear()
  routes.clear()
}
async function risk(search = '') {
  const fetch = routes.get('/api/bybit-quant/risk')
  assert.ok(fetch)
  const response = await fetch(new Request(`http://localhost/api/bybit-quant/risk${search}`))
  return { status: response.status, data: await response.json() }
}
const exec = () => ({ agent: {}, callId: 'durable-demo-stop-fixture', signal: new AbortController().signal })
try {
  const legacy = await (
    await originalFetch(`${origin}/api/v1/demo/status`, {
      headers: { authorization: `Bearer ${observation}` },
    })
  ).json()
  assert.equal(Object.hasOwn(legacy, 'entry_control'), false, 'default status retains the legacy strict shape')
  mount({})
  let view = await risk()
  assert.equal(view.data.environment, 'demo')
  assert.equal(view.data.native, null)
  assert.equal(paperReads, 0)
  assert.equal((await risk('?environment=testnet')).status, 422)
  assert.equal((await risk('?environment=internal_paper')).data.environment, 'internal_paper')
  assert.equal(paperReads, 1)
  await dispose()
  const observed = { demoStatusBaseUrl: origin, demoSessionId: session, demoObservationSocket: observePath }
  mount(observed)
  view = await risk()
  assert.equal(view.data.native.environment, 'demo')
  assert.equal(view.data.native.exposure, null)
  assert.equal(view.data.controlConfigured, false)
  assert.equal(view.data.demoControl.state, 'unconfigured')
  assert.deepEqual(await tools.get('quant_emergency_stop')!.execute({ environment: 'demo' }, exec()), {
    ok: false,
    code: 'demo_control_disabled',
  })
  assert.equal(approvals, 0)
  assert.equal(dispatched.length, 0)
  await dispose()
  mount({ ...observed, demoEntryControlSocket: controlPath })
  statusEntry = null
  assert.equal((await risk()).data.demoControl.state, 'unknown')
  assert.deepEqual(await tools.get('quant_emergency_stop')!.execute({ environment: 'demo' }, exec()), {
    ok: false,
    code: 'unavailable',
  })
  assert.equal(approvals, 0)
  statusEntry = {
    control_enabled: true,
    cancellation_enabled: false,
    mode: 'open',
    frozen: false,
    revision: 0,
    managed_pending: 2,
    outside_native_scope: 1,
    other_open_orders: null,
    latest_cancel_outcome: null,
    latest_cancel_reasons: [],
  }
  assert.equal((await risk()).data.controlConfigured, true)
  const tool = tools.get('quant_emergency_stop')!
  outcome = 'rejected'
  assert.deepEqual(await tool.execute({ environment: 'demo' }, exec()), { ok: false, code: 'approval_rejected' })
  assert.equal(dispatched.length, 0)
  outcome = 'allowed-once'
  const cancelled = new AbortController()
  cancelApproval = () => cancelled.abort()
  assert.deepEqual(await tool.execute({ environment: 'demo' }, { ...exec(), signal: cancelled.signal }), {
    ok: false,
    code: 'approval_cancelled',
  })
  assert.equal(dispatched.length, 0)
  cancelApproval = undefined
  assert.equal(((await tool.execute({ environment: 'demo' }, exec())) as { ok: boolean }).ok, true)
  assert.equal(((await tool.execute({ environment: 'demo' }, exec())) as { ok: boolean }).ok, true)
  assert.equal(journal.size, 1)
  assert.equal(dispatched.length, 2)
  assert.equal(dispatched[0]!.request_id, dispatched[1]!.request_id)
  assert.equal(dispatched[0]!.environment, 'demo')
  assert.equal(dispatched[0]!.session_id, session)
  assert.equal(dispatched[0]!.action, 'stop')
  assert.equal(
    (
      (await tools.get('quant_stop_trading')!.execute(
        { environment: 'demo' },
        {
          ...exec(),
          callId: 'durable-demo-freeze-fixture',
        },
      )) as { ok: boolean }
    ).ok,
    true,
  )
  assert.equal(dispatched[2]!.action, 'freeze')
  assert.equal(journal.size, 2)
  riskEnvironment = 'testnet'
  view = await risk()
  assert.equal(view.data.environment, 'demo')
  assert.equal(view.data.native, null)
  riskEnvironment = 'demo'
  const history = routes.get('/api/bybit-quant/venue-history')
  assert.ok(history)
  const query = `kind=orders&start_ms=1000&end_ms=2000`
  let page = await (await history(new Request(`http://localhost/api/bybit-quant/venue-history?${query}`))).json()
  assert.equal(page.data.environment, 'demo')
  assert.equal(page.data.rows[0].order_id, 'demo-history-order')
  page = await (
    await history(new Request(`http://localhost/api/bybit-quant/venue-history?${query}&page=${page.data.next_page}`))
  ).json()
  assert.equal(page.data.next_page, null)
  assert.equal(
    (await history(new Request('http://localhost/api/bybit-quant/venue-history?kind=orders&start_ms=2&end_ms=1')))
      .status,
    422,
  )
  await dispose()
  mount({ ...observed, demoEntryControlSocket: controlPath, env: 'testnet' })
  const before = requests.length
  assert.deepEqual(await tools.get('quant_emergency_stop')!.execute({ environment: 'demo' }, exec()), {
    ok: false,
    code: 'environment_mismatch',
  })
  assert.equal(requests.length, before)
  console.log(
    'ok Demo actual Host: scoped risk/history, explicit paper, separate control, unknown/denied/aborted approval and durable stop identity',
  )
} finally {
  await dispose()
  globalThis.fetch = originalFetch
  await Promise.all(brokers.map((server) => new Promise<void>((resolve) => server.close(() => resolve()))))
  await new Promise<void>((resolve) => http.close(() => resolve()))
  rmSync(home, { recursive: true, force: true })
}
