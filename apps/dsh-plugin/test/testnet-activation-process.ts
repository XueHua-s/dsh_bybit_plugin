import assert from 'node:assert/strict'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createTestnetReadClient } from '@bybit-quant/quant-api-client'
import { apply } from '../dist/index.js'
import { createLocalCapabilityProvider, localCapabilityScope } from '../dist/lib/local-capability.js'
import type { PluginContext } from '../src/host-runtime.ts'
import { STRATEGY_CENTER_PATH, type StrategyIndex } from '../src/strategy-center-contract.ts'

const [baseUrl, observeSocket, controlSocket, sessionId] = process.argv.slice(2)
assert.ok(baseUrl && observeSocket && controlSocket && sessionId)
const observe = createLocalCapabilityProvider(localCapabilityScope(observeSocket, baseUrl, sessionId, 'testnet'))
const control = createLocalCapabilityProvider(localCapabilityScope(controlSocket, baseUrl, sessionId, 'testnet'))
const client = createTestnetReadClient({
  baseUrl,
  sessionId,
  serviceCapability: observe.resolve,
  controlCapability: control.resolve,
})
try {
  const active = await client.activations()
  assert.ok(active.ok && active.data.active.length === 1)
  const receipt = active.data.active[0]!
  assert.equal(receipt.symbol, 'BTCUSDT')
  const { recorded_at_ms, expires_at_ms, ...input } = receipt
  assert.ok(recorded_at_ms <= expires_at_ms)
  const replay = await client.activateStrategy(input)
  assert.ok(replay.ok)
  assert.deepEqual(replay.data, receipt)
  const selection = await client.selectStrategies(['BTCUSDT'])
  assert.ok(selection.ok)
  assert.equal(selection.data.choices[0]?.strategy_id, receipt.strategy?.strategy_id)

  const state = mkdtempSync(join(tmpdir(), 'bq-activation-host-'))
  const routes = new Map<string, (request: Request) => Response | Promise<Response>>()
  const disposers: Array<() => void | Promise<void>> = []
  const context: PluginContext = {
    credentials: { resolve: async () => undefined },
    systemPrompt: { section() {} },
    tools: { register() {} },
    effect(callback) {
      const cleanup = callback()
      if (typeof cleanup === 'function') disposers.unshift(cleanup)
    },
    inject(_, setup) {
      setup({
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
  try {
    apply(context, {
      env: 'testnet',
      testnetStatusBaseUrl: baseUrl,
      testnetSessionId: sessionId,
      testnetObservationSocket: observeSocket,
      stateFile: join(state, 'state.json'),
      credentialsFile: join(state, 'unused.json'),
    })
    const dashboard = routes.get(STRATEGY_CENTER_PATH)
    assert.ok(dashboard)
    const response = await dashboard(new Request('http://localhost' + STRATEGY_CENTER_PATH))
    assert.equal(response.status, 200)
    const body = (await response.json()) as StrategyIndex
    assert.deepEqual(body.activations, { ok: true, data: active.data })
    assert.ok(body.native.ok && body.native.data.generation === active.data.generation)
  } finally {
    for (const dispose of disposers) await dispose()
    rmSync(state, { recursive: true, force: true })
  }
  console.log('testnet_activation_sdk_ok')
} finally {
  client.close()
  observe.close()
  control.close()
}
