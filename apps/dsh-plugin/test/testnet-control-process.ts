import assert from 'node:assert/strict'
import { dirname, join } from 'node:path'
import { apply } from '../dist/index.js'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.ts'

const [origin, observationSocket, controlSocket, sessionId] = process.argv.slice(2)
assert.ok(origin && observationSocket && controlSocket && sessionId)
const disposers: Array<() => void | Promise<void>> = []
const tools = new Map<string, ToolDefinition>()
const effect: PluginContext['effect'] = (setup) => {
  const close = setup()
  if (close) disposers.unshift(close)
}
const agent = {}
const options = { agent, callId: 'testnet-stop-fixture-call', signal: AbortSignal.timeout(8000) }
let outcome = 'rejected'
let requests = 0
const context: PluginContext = {
  get(name) {
    assert.equal(name, 'approval')
    return {
      async request(input) {
        requests++
        assert.equal(input.agent, agent)
        assert.equal(input.callId, options.callId)
        assert.equal(input.signal, options.signal)
        assert.equal(input.toolName, 'quant_emergency_stop')
        assert.match(input.reason, /tracked Testnet orders/)
        return outcome
      },
    }
  },
  effect,
  systemPrompt: { section() {} },
  tools: {
    register: (definition) => {
      tools.set(definition.name, definition)
    },
  },
  inject() {},
}

try {
  const config = {
    env: 'testnet',
    testnetStatusBaseUrl: origin,
    testnetObservationSocket: observationSocket,
    testnetSessionId: sessionId,
    credentialsFile: join(dirname(observationSocket), 'unused-credentials.json'),
    stateFile: join(dirname(observationSocket), 'unused-state.json'),
  }
  const args = { environment: 'testnet' }
  apply(context, config)
  assert.deepEqual(await tools.get('quant_emergency_stop')!.execute(args, options), {
    ok: false,
    code: 'testnet_control_disabled',
  })
  assert.equal(requests, 0)
  assert.throws(() => apply(context, { ...config, testnetControlSocket: observationSocket }), /invalid_config/)
  apply(context, { ...config, testnetControlSocket: controlSocket })
  const stop = tools.get('quant_emergency_stop')!
  assert.deepEqual(await stop.execute({ ...args, approved: true }, options), { ok: false, code: 'invalid_arguments' })
  assert.deepEqual(await stop.execute(args, { signal: options.signal }), { ok: false, code: 'approval_unavailable' })
  assert.equal(requests, 0)
  assert.deepEqual(await stop.execute(args, options), { ok: false, code: 'approval_rejected' })
  outcome = 'allowed-once'
  const accepted = await stop.execute(args, options)
  assert.ok(
    accepted !== null && typeof accepted === 'object' && 'ok' in accepted && accepted.ok === true && 'data' in accepted,
  )
  const receipt = accepted.data
  assert.ok(receipt !== null && typeof receipt === 'object')
  assert.ok('action' in receipt && receipt.action === 'stop')
  assert.ok('entry_mode' in receipt && receipt.entry_mode === 'stop')
  assert.ok('session_id' in receipt && receipt.session_id === sessionId)
  assert.ok(
    'applied_revision' in receipt && 'entry_revision' in receipt && receipt.applied_revision === receipt.entry_revision,
  )
  assert.equal(requests, 2)
  process.stdout.write('built_host_testnet_control_ok\n')
} finally {
  for (const dispose of disposers) await dispose()
}
