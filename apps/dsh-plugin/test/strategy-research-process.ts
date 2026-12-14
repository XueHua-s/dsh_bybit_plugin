import assert from 'node:assert/strict'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { apply } from '../dist/index.js'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.ts'
import {
  STRATEGY_CENTER_PATH as path,
  STRATEGY_REPLAY_PATH,
  type StrategyIndex,
  type StrategyVersionView,
} from '../src/strategy-center-contract.ts'

const [origin, expectedDataset, socketPath, venueDataset] = process.argv.slice(2)
assert.ok(origin && expectedDataset && socketPath && new URL(origin).hostname === '127.0.0.1')
const temp = mkdtempSync(join(tmpdir(), 'quant-research-client-'))
const previousHome = process.env.DSH_HOME
const nativeFetch = globalThis.fetch
const tools = new Map<string, ToolDefinition>()
const disposers: Array<() => void | Promise<void>> = []
type WebContext = Parameters<Parameters<PluginContext['inject']>[1]>[0]
type Route = Parameters<WebContext['connection']['fetch']['register']>[0]
const routes = new Map<string, Route>()
let transportCalls = 0
let unsafeRequest = false

globalThis.fetch = async (input, options) => {
  const request = new Request(input, options)
  if (
    new URL(request.url).origin !== origin ||
    !/^Bearer [\x21-\x7e]{32,128}$/u.test(request.headers.get('authorization') ?? '') ||
    !['GET', 'POST'].includes(request.method)
  ) {
    unsafeRequest = true
    throw new Error('unexpected_research_destination')
  }
  transportCalls++
  return nativeFetch(request)
}

async function invoke(name: string, args: Record<string, unknown>) {
  const definition = tools.get(`quant_${name}`)
  assert.ok(definition, name)
  assert.equal(definition.parameters.additionalProperties, false)
  assert.ok(Array.isArray(definition.output.schema.oneOf))
  const result = await definition.execute(args, { signal: AbortSignal.timeout(19_000) })
  assert.ok(result && typeof result === 'object')
  return result as Record<string, unknown>
}

async function dashboard(query?: Record<string, string>) {
  const route = routes.get(path)
  assert.ok(route)
  assert.deepEqual(route.methods, ['GET'])
  const url = new URL(path, 'http://127.0.0.1:8766')
  url.search = new URLSearchParams(query).toString()
  const response = await route.fetch(new Request(url))
  assert.equal(response.headers.get('cache-control'), 'no-store')
  return response
}

try {
  process.env.DSH_HOME = temp
  const context: PluginContext = {
    credentials: {
      resolve() {
        throw new Error('research must not read credentials')
      },
    },
    tools: {
      register: (definition) => {
        tools.set(definition.name, definition)
      },
    },
    systemPrompt: { section() {} },
    effect(callback) {
      const dispose = callback()
      if (dispose !== undefined) disposers.unshift(dispose)
    },
    inject(_, use) {
      use({
        effect: context.effect,
        connection: {
          fetch: {
            register(route) {
              routes.set(route.path, route)
            },
          },
        },
      })
    },
  }
  apply(context, {
    env: 'testnet',
    engineBaseUrl: origin,
    engineCapabilitySocket: socketPath,
    stateFile: join(temp, 'state.json'),
    credentialsFile: join(temp, 'unused.json'),
  })
  const sma = { strategy_id: 'sma_cross', version: '0.1.0' }
  const momentum = { strategy_id: 'ts_momentum', version: '0.1.0' }
  const multiTimeframe = { strategy_id: 'multi_timeframe_momentum', version: '0.1.0' }
  const dataset = { dataset_version: expectedDataset }
  assert.deepEqual(await invoke('select_strategy', { symbol: 'BTCUSDT' }), {
    ok: false,
    code: 'testnet_observation_disabled',
  })
  assert.deepEqual(await invoke('run_backtest', { ...dataset, ...sma, path: 'unknown' }), {
    ok: false,
    code: 'invalid_arguments',
  })
  assert.deepEqual(await invoke('compare_strategies', { ...dataset, strategies: [sma, sma] }), {
    ok: false,
    code: 'invalid_arguments',
  })
  assert.equal(transportCalls, 0)
  assert.equal((await dashboard({ strategy_id: '../../state', version: '0.1.0' })).status, 422)
  assert.equal(transportCalls, 0)
  const index = (await (await dashboard()).json()) as StrategyIndex
  assert.equal(index.view, 'index')
  assert.ok(index.catalog.ok && index.catalog.data.datasets.some((row) => row.dataset_version === expectedDataset))
  assert.deepEqual(index.native, { ok: false, code: 'disabled' })

  const catalog = await invoke('list_strategies', {})
  assert.equal(catalog.ok, true)
  const listed = catalog.data as { datasets: Array<{ dataset_version: string }> }
  assert.ok(listed.datasets.some((row) => row.dataset_version === expectedDataset))
  const details = await invoke('get_strategy_details', sma)
  assert.equal(details.ok, true)
  assert.equal((details.data as { strategy_id: string }).strategy_id, 'sma_cross')

  assert.deepEqual(await invoke('get_strategy_performance', { ...dataset, ...sma }), { ok: false, code: 'not_found' })
  const missing = (await (await dashboard({ ...dataset, ...sma })).json()) as StrategyVersionView
  assert.deepEqual(missing.report, { ok: false, code: 'not_found' })
  const first = await invoke('run_backtest', { ...dataset, ...sma })
  assert.equal(first.ok, true)
  assert.deepEqual(await invoke('get_strategy_performance', { ...dataset, ...sma }), first)
  const displayed = (await (await dashboard({ ...dataset, ...sma })).json()) as StrategyVersionView
  assert.equal(displayed.detail.ok, true)
  assert.ok(displayed.report?.ok)
  assert.deepEqual(displayed.report.data, first.data)

  const comparison = await invoke('compare_strategies', { ...dataset, strategies: [sma, momentum, multiTimeframe] })
  assert.equal(comparison.ok, true)
  const report = comparison.data as {
    replays: Array<{
      strategy_id: string
      engine: string
      windows: Array<{ phase: string; samples: number; signal_ready_samples: number }>
    }>
    research_only: boolean
    deployment_eligible: boolean
  }
  assert.deepEqual(
    report.replays.map((row) => row.strategy_id),
    ['sma_cross', 'ts_momentum', 'multi_timeframe_momentum'],
  )
  assert.ok(report.replays.every((row) => row.engine === 'nautilus_trader' && row.windows.length >= 5))
  const newRule = report.replays.find((row) => row.strategy_id === multiTimeframe.strategy_id)
  assert.ok(newRule?.windows.every((window) => window.signal_ready_samples === window.samples))
  assert.equal(report.research_only, true)
  assert.equal(report.deployment_eligible, false)
  if (venueDataset !== undefined) {
    assert.ok(
      index.catalog.ok &&
        index.catalog.data.datasets.some((row) => 'kind' in row && row.dataset_version === venueDataset),
    )
    const basis = { strategy_id: 'funding_basis', version: '0.1.0' }
    const book = { strategy_id: 'order_book_imbalance', version: '0.1.0' }
    const venue = { dataset_version: venueDataset }
    const query = { ...venue, ...basis }
    const action = routes.get(STRATEGY_REPLAY_PATH)
    assert.ok(action)
    assert.deepEqual(action.methods, ['POST'])
    const url = new URL(STRATEGY_REPLAY_PATH, 'http://dsh.internal')
    url.search = new URLSearchParams(query).toString()
    const atStart = transportCalls
    const post = (headers: HeadersInit, body?: string) =>
      action.fetch(new Request(url, { method: 'POST', headers, ...(body === undefined ? {} : { body }) }))
    assert.equal((await post({})).status, 403)
    assert.equal(
      (await post({ host: '127.0.0.1:8766', origin: 'http://127.0.0.1:9999', 'x-bybit-quant-action': 'run-replay' }))
        .status,
      403,
    )
    assert.equal((await post({ 'sec-fetch-site': 'cross-site', 'x-bybit-quant-action': 'run-replay' })).status, 403)
    assert.equal((await post({ 'x-bybit-quant-action': 'run-replay' }, '{}')).status, 422)
    assert.equal(transportCalls, atStart)
    const response = await post({
      host: '127.0.0.1:8766',
      origin: 'http://127.0.0.1:8766',
      'sec-fetch-site': 'same-origin',
      'x-bybit-quant-action': 'run-replay',
    })
    assert.equal(response.status, 200)
    const replay = await response.json()
    assert.equal(replay.ok, true)
    assert.deepEqual(await invoke('get_strategy_performance', query), replay)
    const shown = (await (await dashboard(query)).json()) as StrategyVersionView
    assert.deepEqual(shown.report, replay)
    assert.equal(await invoke('run_backtest', { ...venue, ...sma }).then((result) => result.code), 'invalid_request')
    const compared = await invoke('compare_strategies', { ...venue, strategies: [book, basis] })
    assert.equal(compared.ok, true)
    const eventReport = compared.data as {
      replays: Array<{ strategy_id: string; windows: Array<{ samples: number }> }>
    }
    assert.deepEqual(
      eventReport.replays.map((row) => row.strategy_id),
      [book.strategy_id, basis.strategy_id],
    )
    assert.equal(eventReport.replays[0]?.windows.at(-1)?.samples, 12)
    assert.deepEqual(eventReport.replays[1], replay.data.replays[0])
  }
  assert.equal(unsafeRequest, false)
  console.log(`strategy_host_research_ok dataset=${expectedDataset} requests=${transportCalls}`)
} finally {
  for (const dispose of disposers) await dispose()
  globalThis.fetch = nativeFetch
  if (previousHome === undefined) delete process.env.DSH_HOME
  else process.env.DSH_HOME = previousHome
  rmSync(temp, { recursive: true, force: true })
}
