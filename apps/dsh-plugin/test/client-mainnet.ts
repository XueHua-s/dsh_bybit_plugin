import assert from 'node:assert/strict'
import { mock } from 'node:test'
import type { MainnetOwnerStatus } from '@bybit-quant/quant-api-client'
import { mainnetPanel } from '../src/client-mainnet.ts'
import { en } from '../src/client-assets.ts'
import { browserStatusHarness } from './client-fixtures.ts'

const t = (key: string) => en[key as keyof typeof en] ?? key
const harness = () => browserStatusHarness((runtime) => () => mainnetPanel(runtime)({ t }), en.mainnetCheck)
const status = (patch: Partial<MainnetOwnerStatus> = {}) => ({
  ok: true,
  status: 200,
  data: {
    environment: 'mainnet',
    protected: true,
    order_submission_allowed: false,
    native_state: 'protected',
    session_id: 'observed-fixture',
    state: 'observing',
    generation: 1,
    reconciliation_revision: 3,
    reconciliation_fresh: true,
    reconciliation_complete: true,
    reconciliation_failed: false,
    reconciliation_latency_ms: 10,
    reconciliation_reason: null,
    private_stream_healthy: true,
    private_stream_reason: null,
    queued_events: 0,
    reconnects: 1,
    process_cpu_percent: 2,
    process_peak_rss_bytes: 1048576,
    ...patch,
  } satisfies MainnetOwnerStatus,
})

const originalFetch = globalThis.fetch
mock.timers.enable({ apis: ['Date', 'setTimeout'], now: 1_795_452_000_000 })
try {
  const card = harness()
  assert.equal(card.requests.length, 0)
  assert.ok(card.summary().includes(en.mainnetStatusInitial))
  card.check()
  card.render()
  const first = card.requests[0]!
  assert.equal(first.input, '/api/bybit-quant?view=mainnet')
  assert.equal(first.init.method, 'GET')
  assert.equal(first.init.credentials, 'same-origin')
  assert.equal(first.init.cache, 'no-store')
  assert.equal(first.init.body, undefined)
  first.respond(
    status({
      reconciliation_age_ms: 1250,
      strategy_activity: {
        queue_depth: 0,
        risk_vetoes: 0,
        latest: {
          strategy_id: 'sma_cross',
          strategy_version: '1.0.0',
          age_ms: 4200,
          recorded_outcome: 'handed_off',
          command_state: 'accepted',
        },
      },
      emergency: {
        sequence: 2,
        permit_active: true,
        pending_orders: 1,
        claimed_pending: 1,
        claimed_settled: 0,
        outside_orders: 2,
      },
      position_exit: {
        sequence: 3,
        request_id: 'fixture-exit',
        symbol: 'BTCUSDT',
        expires_at_ms: Date.now(),
        command_state: 'cancelled',
        filled_quantity: '0.001',
      },
    }),
  )
  await card.settle()
  assert.ok(card.summary().includes(en.mainnetProtected))
  assert.ok(card.summary().includes(`${en.mainnetReconciliationAge}1.3 s`))
  assert.ok(card.summary().includes(`${en.mainnetProposalQueue}0`))
  assert.ok(card.summary().includes(`${en.mainnetRiskVetoes}0`))
  assert.ok(card.summary().includes(`${en.mainnetLatestProposal}sma_cross · 1.0.0 · ${en.mainnetProposalAccepted}`))
  assert.ok(card.summary().includes(`${en.mainnetProposalAge}4.2 s`))
  assert.ok(card.summary().includes(`${en.mainnetCancelProgress}1 / 1 / 2`))
  assert.ok(card.summary().includes(`BTCUSDT · ${en.mainnetExitCancelled} · ${en.mainnetExitQuantity} 0.001`))
  assert.ok(card.summary().includes('fixture-exit'))

  card.check()
  card.render()
  card.requests.at(-1)!.respond(
    status({
      protected: false,
      native_state: 'connected',
      order_submission_allowed: true,
      authorized_until_ms: Date.now() + 200,
    }),
  )
  await card.settle()
  assert.ok(card.summary().includes(en.mainnetEntryAllowed))
  assert.ok(!card.summary().includes(en.mainnetReconciliationAge))
  assert.ok(!card.summary().includes(en.mainnetProposalQueue))
  mock.timers.tick(200)
  assert.ok(card.summary().includes(en.mainnetStatusStale))
  assert.ok(!card.summary().includes(en.mainnetEntryAllowed))

  card.check()
  card.render()
  card.requests.at(-1)!.respond({ ok: false, code: 'mainnet_observation_disabled' })
  await card.settle()
  assert.ok(card.summary().includes(en.mainnetStatusDisabled))
  assert.ok(!card.summary().includes('fixture-exit'))

  card.check()
  card.render()
  card.requests.at(-1)!.respond(status({ order_submission_allowed: true }))
  await card.settle()
  assert.ok(card.summary().includes(en.mainnetStatusUnavailable))

  card.check()
  card.render()
  mock.timers.tick(5000)
  assert.ok(card.summary().includes(en.mainnetStatusUnavailable))
  assert.equal(card.requests.at(-1)!.init.signal?.aborted, true)

  card.check()
  card.render()
  const inFlight = card.requests.at(-1)!
  card.unmount()
  assert.equal(inFlight.init.signal?.aborted, true)
  inFlight.respond(status())
  await card.settle()
  assert.equal(card.writesAfterUnmount(), 0)
  console.log('ok Mainnet Client status: read-only refresh, protected facts, expiry, invalid status and unmount')
} finally {
  mock.timers.reset()
  globalThis.fetch = originalFetch
}
