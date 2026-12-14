import assert from 'node:assert/strict'
import { dirname, join } from 'node:path'
import { setTimeout as pause } from 'node:timers/promises'
import { apply } from '../dist/index.js'
import type { PluginContext, ToolDefinition } from '../src/host-runtime.ts'

const [origin, observer, controller, session, operation] = process.argv.slice(2)
const stopLoss = operation === 'stop-loss'
const takeProfit = operation === 'take-profit'
const conditional = stopLoss || takeProfit
const reduce =
  conditional || operation === 'reduce-partial' || operation === 'reduce-full' || operation === 'reduce-partial-ioc'
const quantity = operation === 'reduce-partial' || stopLoss ? '0.001' : '0.002'
const limit = stopLoss ? '9899.9' : takeProfit ? '10099.9' : '9999.9'
const trigger = stopLoss ? '9900' : '10100'
assert.ok(
  origin &&
    observer &&
    controller &&
    session &&
    (reduce || operation === 'enable' || operation === 'stop' || operation === 'emergency'),
)
const tools = new Map<string, ToolDefinition>()
const disposers: Array<() => void | Promise<void>> = []
const agent = {}
const signal = AbortSignal.timeout(10_000)
let decision: 'allowed-once' | 'rejected' = 'rejected'
let prompts = 0
const ctx: PluginContext = {
  systemPrompt: { section() {} },
  credentials: {
    async resolve() {
      throw new Error('control uses a local capability')
    },
  },
  tools: {
    register: (tool) => {
      tools.set(tool.name, tool)
    },
  },
  effect(factory) {
    const dispose = factory()
    if (dispose) disposers.unshift(dispose)
  },
  inject: (_, use) => use({ effect: ctx.effect, connection: { fetch: { register() {} } } }),
  get(name) {
    assert.equal(name, 'approval')
    return {
      async request(input) {
        assert.equal(input.agent, agent)
        assert.equal(input.signal, signal)
        if (operation === 'enable' && input.callId === 'mainnet fixture stop before dispatch') {
          assert.equal(input.toolName, 'quant_stop_trading')
          assert.match(input.reason ?? '', new RegExp(session, 'u'))
        } else if (operation === 'enable') {
          assert.equal(input.toolName, 'quant_enable_live_trading')
          assert.equal(input.callId, `mainnet fixture ${decision === 'rejected' ? 'denied' : 'approved'}`)
          assert.match(input.reason, /mainnet-fixture-account/u)
          assert.match(input.reason, /BTCUSDT/u)
          assert.match(input.reason, /40 seconds/u)
          assert.match(input.reason, /Maximum order 15 USDT/u)
        } else if (reduce) {
          assert.equal(input.toolName, 'quant_reduce_mainnet_position')
          assert.equal(input.callId, `mainnet fixture ${operation}`)
          assert.match(input.reason ?? '', /BTCUSDT current long position 0\.002/u)
          assert.ok(input.reason?.includes(`${conditional ? 'GTC' : 'IOC'} sell of ${quantity} at limit ${limit} USDT`))
          if (conditional) {
            assert.ok(
              input.reason?.includes(
                `${stopLoss ? 'Stop-loss' : 'Take-profit'} triggers when LastPrice ${stopLoss ? 'falls' : 'rises'} to ${trigger} USDT.`,
              ),
            )
          }
          assert.match(input.reason ?? '', /Preview expires at \d{4}-\d\d-\d\dT\S+Z/u)
        } else {
          assert.equal(input.toolName, operation === 'emergency' ? 'quant_emergency_stop' : 'quant_stop_trading')
          assert.equal(input.callId, `mainnet fixture ${operation}`)
          assert.match(input.reason ?? '', new RegExp(session, 'u'))
          if (operation === 'emergency') assert.match(input.reason ?? '', /tracked working orders/u)
        }
        prompts += 1
        return decision
      },
    }
  },
}
const args = { environment: 'mainnet' }
const settings = {
  env: 'live',
  mainnetStatusBaseUrl: origin,
  mainnetObservationSocket: observer,
  mainnetControlSocket: controller,
  mainnetSessionId: session,
  credentialsFile: join(dirname(observer), 'unused-control-credentials.json'),
  stateFile: join(dirname(observer), 'unused-control-state.json'),
}
const auth = (callId: string) => ({ agent, callId, signal })

try {
  apply(ctx, settings)
  const observe = async () => {
    const result = (await tools.get('quant_get_mainnet_observation')!.execute(args, { signal })) as {
      ok: boolean
      data: {
        order_submission_allowed: boolean
        authorized_until_ms: number | null
        protected: boolean
        emergency?: { sequence: number } | null
        position_exit: { sequence: number } | null
      }
    }
    assert.equal(result.ok, true, JSON.stringify(result))
    return result.data
  }
  const status = async () => (await observe()).order_submission_allowed
  const checkRejectedStop = async (stop: ToolDefinition, callId: string) => {
    const before = await observe()
    assert.deepEqual(await stop.execute(args, auth(callId)), { ok: false, code: 'approval_rejected' })
    const after = await observe()
    assert.equal(after.authorized_until_ms, before.authorized_until_ms)
    assert.equal(after.order_submission_allowed, before.order_submission_allowed)
    assert.equal(after.protected, !before.order_submission_allowed)
    return after
  }
  if (operation === 'enable') {
    const enable = tools.get('quant_enable_live_trading')!
    const bounded = { ...args, duration_seconds: 40 }
    assert.deepEqual(await enable.execute({ ...bounded, approval_ref: 'model-input' }, auth('ignored')), {
      ok: false,
      code: 'invalid_arguments',
    })
    assert.deepEqual(await enable.execute(bounded, { signal }), { ok: false, code: 'approval_unavailable' })
    assert.deepEqual(await enable.execute(bounded, auth('mainnet fixture denied')), {
      ok: false,
      code: 'approval_rejected',
    })
    assert.equal(await status(), false)
    decision = 'allowed-once'
    const result = (await enable.execute(bounded, auth('mainnet fixture approved'))) as {
      ok: boolean
      data: { session_id: string; expires_at_ms: number }
    }
    assert.equal(result.ok, true, JSON.stringify(result))
    assert.equal(result.data.session_id, session)
    assert.ok(result.data.expires_at_ms > Date.now())
    assert.equal(prompts, 2)
    // Prove rejection preserves an active grant before an order lookup can invalidate it.
    const deadline = performance.now() + 2_000
    while (!(await status()) && performance.now() < deadline) await pause(50, undefined, { signal })
    decision = 'rejected'
    const active = await checkRejectedStop(tools.get('quant_stop_trading')!, 'mainnet fixture stop before dispatch')
    assert.equal(active.order_submission_allowed, true)
    assert.equal(active.authorized_until_ms, result.data.expires_at_ms)
    assert.equal(prompts, 3)
  } else if (reduce) {
    const exit = tools.get('quant_reduce_mainnet_position')!
    const intent = {
      ...args,
      symbol: 'BTCUSDT',
      quantity,
      limit_price: limit,
      ...(conditional ? { condition: { action: stopLoss ? 'stop_loss' : 'take_profit', trigger_price: trigger } } : {}),
    }
    const caller = auth(`mainnet fixture ${operation}`)
    assert.deepEqual(await exit.execute({ ...intent, side: 'sell' }, caller), { ok: false, code: 'invalid_arguments' })
    if (conditional) {
      assert.deepEqual(await exit.execute({ ...intent, condition: { action: 'stop_loss' } }, caller), {
        ok: false,
        code: 'invalid_arguments',
      })
    }
    assert.deepEqual(await exit.execute(intent, { signal }), { ok: false, code: 'approval_unavailable' })
    assert.deepEqual(await exit.execute(intent, caller), { ok: false, code: 'approval_rejected' })
    assert.equal((await observe()).position_exit, null)
    decision = 'allowed-once'
    const result = (await exit.execute(intent, caller)) as { ok: boolean; data: { revocation_sequence: number } }
    assert.equal(result.ok, true, JSON.stringify(result))
    assert.ok(result.data.revocation_sequence > 0)
    const observed = await observe()
    assert.equal(observed.order_submission_allowed, false)
    assert.ok(observed.position_exit?.sequence)
    assert.equal(prompts, 2)
  } else {
    const stop = tools.get(operation === 'emergency' ? 'quant_emergency_stop' : 'quant_stop_trading')!
    const caller = auth(`mainnet fixture ${operation}`)
    if (operation === 'emergency') {
      assert.deepEqual(await stop.execute(args, caller), { ok: false, code: 'approval_rejected' })
      assert.equal((await observe()).emergency, null)
    } else {
      // A fill may arrive after an incomplete lookup already fenced this grant.
      const settled = await checkRejectedStop(stop, caller.callId)
      if (settled.protected) assert.equal(settled.authorized_until_ms, null)
    }
    decision = 'allowed-once'
    const result = (await stop.execute(args, caller)) as { ok: boolean }
    assert.equal(result.ok, true, JSON.stringify(result))
    assert.equal(await status(), false)
    if (operation === 'emergency') assert.ok((await observe()).emergency?.sequence)
    assert.equal(prompts, 2)
  }
  process.stdout.write(`built_host_mainnet_${operation}_ok\n`)
} finally {
  for (const dispose of disposers) await dispose()
}
