import assert from 'node:assert/strict'
import { mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { Ajv } from 'ajv'
import { apply } from '../dist/index.js'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.ts'

const namedTools = [
  'bybit_test_connection',
  'bybit_get_account',
  'bybit_list_instruments',
  'bybit_get_market_data',
  'bybit_get_positions',
  'bybit_get_orders',
  'quant_analyze_market',
  'quant_detect_market_regime',
  'quant_analyze_sentiment',
  'quant_get_market_snapshot',
  'quant_list_strategies',
  'quant_get_strategy_details',
  'quant_select_strategy',
  'quant_get_strategy_performance',
  'quant_run_backtest',
  'quant_compare_strategies',
  'quant_research_factor',
  'quant_generate_strategy_candidate',
  'quant_evaluate_model',
  'quant_get_research_report',
  'quant_get_portfolio',
  'quant_get_positions',
  'quant_get_orders',
  'quant_start_paper_trading',
  'quant_stop_trading',
  'quant_enable_live_trading',
  'quant_emergency_stop',
  'quant_get_mainnet_strategy_plan',
  'quant_request_mainnet_strategy',
  'quant_get_mainnet_strategy_receipt',
  'quant_get_mainnet_observation',
]
const folder = await mkdtemp(join(tmpdir(), 'bybit-contracts-'))
const previousHome = process.env.DSH_HOME
const previousFetch = globalThis.fetch
let network = 0
let credentials = 0
const byProfile: Record<string, number> = {}
const all = new Set<string>()
const failures: string[] = []
try {
  process.env.DSH_HOME = folder
  globalThis.fetch = async () => {
    network++
    throw new Error('unexpected network access')
  }
  const profiles = {
    default: { env: 'testnet' },
    strategy: {
      env: 'testnet',
      aiBackgroundEnvironment: 'testnet',
      testnetStatusBaseUrl: 'http://127.0.0.1:8767',
      testnetSessionId: 'fixture',
      testnetObservationSocket: join(folder, 'observe.sock'),
      testnetProposalSocket: join(folder, 'propose.sock'),
    },
    demo: {
      env: 'demo',
      demoStatusBaseUrl: 'http://127.0.0.1:8767',
      demoSessionId: 'fixture',
      demoObservationSocket: join(folder, 'demo.sock'),
    },
    live: {
      env: 'live',
      mainnetStatusBaseUrl: 'http://127.0.0.1:8767',
      mainnetSessionId: 'fixture',
      mainnetObservationSocket: join(folder, 'mainnet.sock'),
      mainnetControlSocket: join(folder, 'control.sock'),
      mainnetProposalSocket: join(folder, 'proposal.sock'),
      aiBackgroundEnvironment: 'live',
    },
    liveProposalOnly: {
      env: 'live',
      mainnetStatusBaseUrl: 'http://127.0.0.1:8767',
      mainnetSessionId: 'fixture-proposal-only',
      mainnetObservationSocket: join(folder, 'mainnet-proposal-only.sock'),
      mainnetProposalSocket: join(folder, 'proposal-only.sock'),
      aiBackgroundEnvironment: 'live',
    },
  }
  for (const [id, config] of Object.entries(profiles)) {
    const registry = new Map<string, ToolDefinition>()
    const context: PluginContext = {
      tools: {
        register(definition) {
          assert.ok(!registry.has(definition.name))
          registry.set(definition.name, definition)
        },
      },
      credentials: {
        async resolve() {
          credentials++
          return undefined
        },
      },
      systemPrompt: { section() {} },
      effect() {},
      inject() {},
    }
    apply(context, {
      ...config,
      autoRefresh: false,
      aiEnabled: false,
      aiBackgroundLoopEnabled: false,
      aiScheduledReviewEnabled: false,
      stateFile: join(folder, id + '-state.json'),
      credentialsFile: join(folder, 'absent.json'),
    })
    byProfile[id] = registry.size
    assert.equal(registry.has('quant_request_testnet_strategy'), id === 'strategy')
    for (const name of [
      'quant_get_mainnet_strategy_plan',
      'quant_request_mainnet_strategy',
      'quant_get_mainnet_strategy_receipt',
    ]) {
      assert.equal(
        registry.has(name),
        id === 'live' || id === 'liveProposalOnly',
        `${name} is scoped to a configured live proposal capability`,
      )
    }
    assert.equal(registry.has('quant_get_mainnet_observation'), true)
    if (id !== 'live' && id !== 'liveProposalOnly') {
      assert.deepEqual(await registry.get('quant_get_mainnet_observation')?.execute({ environment: 'mainnet' }, {}), {
        ok: false,
        code: 'environment_mismatch',
      })
    }
    for (const tool of registry.values()) {
      all.add(tool.name)
      const ajv = new Ajv({ strict: false, logger: false })
      const args = ajv.compile(tool.parameters)
      const result = ajv.compile(tool.output.schema)
      for (const value of [{ unrelatedFixtureField: 'unused' }, [], null]) {
        if (args(value)) failures.push(tool.name + ' declared invalid input valid')
      }
      for (const value of [{}, { unrelatedFixtureField: true }, [], null]) {
        if (result(value)) failures.push(tool.name + ' declared an unrelated result valid')
      }
      // DSH may supply a non-object at the runtime boundary even though its TS interface expects a record.
      for (const invalid of [null, []]) {
        const value: unknown = await Reflect.apply(tool.execute, tool, [invalid, {}])
        assert.deepEqual(value, { ok: false, code: 'invalid_arguments' }, tool.name)
        if (!result(value)) failures.push(tool.name + ' did not declare its invalid_arguments response')
      }
    }
  }
  for (const name of [...namedTools, 'quant_request_testnet_strategy']) assert.ok(all.has(name), name)
  assert.equal(network, 0)
  assert.equal(credentials, 0)
  assert.deepEqual([...new Set(failures)], [])
  console.log('Registered tool contracts', {
    byProfile,
    distinct: all.size,
    named: namedTools.length,
    network,
    credentials,
  })
} finally {
  globalThis.fetch = previousFetch
  if (previousHome === undefined) delete process.env.DSH_HOME
  else process.env.DSH_HOME = previousHome
  await rm(folder, { recursive: true, force: true })
}
