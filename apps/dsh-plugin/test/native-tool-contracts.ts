import assert from 'node:assert/strict'
import { chmodSync, mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { createTestnetReadClient } from '@bybit-quant/quant-api-client'
import { apply } from '../dist/index.js'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.ts'
import { assertNativeOutput, nativeToolNames, outputValidator } from './native-tool-contract-check.ts'
import { nativeCommand, nativePlan, nativeReceipt, nativeStatus } from './native-tool-contract-fixtures.ts'

/** Actual Host registration plus SDK-generated results; all accounts, sockets and exchanges are synthetic. */
export async function checkNativeToolContracts(): Promise<void> {
  const directory = mkdtempSync(join(tmpdir(), 'bq-native-contract-'))
  chmodSync(directory, 0o700)
  const tools = new Map<string, ToolDefinition>()
  const disposers: Array<() => void | Promise<void>> = []
  let credentialReads = 0
  const ctx: PluginContext = {
    credentials: {
      async resolve() {
        credentialReads++
        return undefined
      },
    },
    tools: {
      register(tool) {
        tools.set(tool.name, tool)
      },
    },
    systemPrompt: { section() {} },
    effect(factory) {
      const cleanup = factory()
      if (cleanup) disposers.push(cleanup)
    },
    inject() {},
  }
  const client = createTestnetReadClient({
    baseUrl: 'http://127.0.0.1:8767',
    sessionId: 'fixture',
    serviceCapability: () => 'synthetic-contract-observation-000001',
    proposalCapability: () => 'synthetic-contract-proposal-000001',
    fetch: async (input) => {
      const request = new Request(input)
      const path = new URL(request.url).pathname
      if (path.endsWith('/status')) return Response.json(nativeStatus)
      if (path.endsWith('/commands/by-request')) return Response.json(nativeCommand)
      if (path.endsWith('/strategy-plan')) return Response.json(nativePlan)
      return Response.json(nativeReceipt, { status: request.method === 'POST' ? 202 : 200 })
    },
  })
  try {
    apply(ctx, {
      env: 'testnet',
      aiBackgroundEnvironment: 'testnet',
      testnetStatusBaseUrl: 'http://127.0.0.1:8767',
      testnetSessionId: 'fixture',
      testnetObservationSocket: join(directory, 'observe.sock'),
      testnetProposalSocket: join(directory, 'propose.sock'),
      credentialsFile: join(directory, 'absent.json'),
      stateFile: join(directory, 'state.json'),
    })
    for (const name of nativeToolNames) {
      const definition = tools.get(name)
      assert.ok(definition, `missing registrar: ${name}`)
      outputValidator(definition)
      assertNativeOutput(definition, await definition.execute({ invalid: true }, {}))
    }
    const check = (name: string, value: unknown) => {
      const definition = tools.get(name)
      assert.ok(definition)
      assertNativeOutput(definition, value)
      return outputValidator(definition)
    }
    const observed = await client.status()
    const command = await client.command('original')
    const plan = await client.strategyPlan(['BTCUSDT'])
    const receipt = await client.strategyReceipt('original')
    const submitted = await client.submitStrategy({
      request_id: 'original',
      symbols: ['BTCUSDT'],
      entry_revision: 1,
    })
    for (const [label, value] of Object.entries({ observed, command, plan, receipt, submitted }))
      assert.equal(value.ok, true, `${label}: ${value.ok ? 'ok' : value.code}`)
    check('quant_get_testnet_observation', observed)
    check('quant_get_testnet_observation', command)
    check('quant_get_testnet_strategy_plan', plan)
    const acceptsReceipt = check('quant_get_testnet_strategy_receipt', receipt)
    assert.equal(acceptsReceipt(submitted), false, 'read receipt must not advertise submission status 202')
    check('quant_request_testnet_strategy', submitted)
    check('quant_request_testnet_strategy', receipt) // Duplicate/recovery reads return 200.
    for (const [name, value] of [
      ['quant_get_testnet_observation', { ok: false, code: 'testnet_observation_disabled' }],
      ['quant_get_testnet_strategy_plan', { ok: false, code: 'invalid_request' }],
      ['quant_request_testnet_strategy', { ok: false, code: 'testnet_cycle_not_authorized' }],
      [
        'quant_request_testnet_strategy',
        { ok: false, code: 'testnet_request_already_pending', request_id: 'original' },
      ],
      ['quant_request_testnet_strategy', { ok: false, code: 'testnet_request_unconfirmed', request_id: 'original' }],
    ] as const)
      check(name, value)
    for (const value of [observed, command, plan, receipt]) {
      assert.ok(value.ok)
      const name =
        value === plan
          ? 'quant_get_testnet_strategy_plan'
          : value === receipt
            ? 'quant_get_testnet_strategy_receipt'
            : 'quant_get_testnet_observation'
      const validator = outputValidator(tools.get(name)!)
      assert.equal(validator({ ...value, data: { ...value.data, undeclared: 'no' } }), false)
      assert.equal(validator({ ...value, data: { ...value.data, environment: 'live' } }), false)
      assert.equal(validator({ ...value, data: {} }), false)
      assert.equal(validator({ ...value, code: 'not_found' }), false)
    }
    const strategy = tools.get('quant_request_testnet_strategy')!
    const denied = await strategy.execute({ symbols: ['BTCUSDT'], cycleId: 'not-an-authorized-cycle' }, {})
    check(strategy.name, denied)
    assert.deepEqual(denied, { ok: false, code: 'testnet_cycle_not_authorized' })
    for (const name of ['quant_get_paper_status', 'quant_start_paper', 'quant_stop_paper'])
      check(name, await tools.get(name)!.execute({}, {}))
    for (const name of ['quant_start_paper', 'quant_stop_paper', 'quant_submit_paper_order']) {
      const recovery =
        name === 'quant_submit_paper_order'
          ? { action: 'query_request', request_id: 'original' }
          : { action: 'query_status' }
      const uncertain = {
        source: 'quant-engine-paper',
        environment: 'internal_paper',
        synthetic: true,
        configured: true,
        control_enabled: true,
        ok: false,
        code: 'outcome_uncertain',
        cause: 'timeout',
        recovery,
      }
      const validator = check(name, uncertain)
      assert.equal(validator({ ...uncertain, data: {} }), false)
      assert.equal(validator({ ...uncertain, cause: 'server-private-error-text' }), false)
      assert.equal(validator({ ...uncertain, recovery: { ...recovery, extra: true } }), false)
      assert.equal(validator({ ...uncertain, recovery: { action: 'resubmit' } }), false)
      assert.equal(outputValidator(tools.get('quant_get_paper_status')!)(uncertain), false)
    }
    const submissionOutput = outputValidator(strategy)
    assert.equal(submissionOutput({ ok: false, code: 'testnet_request_unconfirmed' }), false)
    assert.equal(submissionOutput({ ok: false, code: 'invented_private_error' }), false)
    assert.equal(credentialReads, 0)
    console.log(
      'ok native tool contracts: 16 actual registrations, configured strategy, both observations, SDK fixtures, closed failures and no credentials',
    )
  } finally {
    client.close()
    for (const dispose of disposers.toReversed()) await dispose()
    rmSync(directory, { recursive: true, force: true })
  }
}

if (process.argv[1] !== undefined && import.meta.url === pathToFileURL(process.argv[1]).href)
  await checkNativeToolContracts()
