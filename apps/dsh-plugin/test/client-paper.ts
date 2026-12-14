import assert from 'node:assert/strict'
import { browserStatusHarness } from './client-fixtures.ts'
import { paperPanel } from '../src/client-paper.ts'
import type { PaperStatus } from '@bybit-quant/quant-api-client'
import type { PaperStatusResult } from '../src/lib/engine-paper.js'

const context = {
  source: 'quant-engine-paper',
  environment: 'internal_paper',
  synthetic: true,
  configured: true,
  control_enabled: true,
} as const
const status = (patch: Partial<PaperStatus> = {}): PaperStatusResult => ({
  ...context,
  ok: true,
  status: 200,
  data: {
    environment: 'internal_paper',
    synthetic: true,
    session_id: 'native-ui-test',
    generation: 0,
    pending_reservations: 0,
    state: 'idle',
    ready: false,
    native_process_alive: false,
    ...patch,
  },
})

const harness = () => browserStatusHarness(paperPanel, 'Check status / 检查状态')

const originalFetch = globalThis.fetch
try {
  const card = harness()
  assert.equal(card.requests.length, 0, 'mount is passive and does not start or poll a service')
  assert.ok(card.summary().includes('Not checked / 尚未检查'))
  assert.ok(card.summary().includes('Synthetic · no exchange connection'))
  assert.ok(card.summary().includes('Status is observation-only'))
  assert.ok(!card.summary().includes('Start paper'))
  assert.ok(!card.summary().includes('Stop paper'))
  card.check(true)
  card.render()
  assert.equal(card.requests.length, 1, 'rapid repeated status checks share one request')
  const request = card.requests[0]!
  assert.equal(request.input, '/api/bybit-quant/paper')
  assert.equal(request.init.method, 'GET')
  assert.equal(request.init.credentials, 'same-origin')
  assert.equal(request.init.cache, 'no-store')
  assert.equal(request.init.body, undefined)
  request.respond(status())
  await card.settle()
  assert.ok(card.summary().includes('Execution ready / 执行就绪: false'))
  assert.ok(!card.summary().includes('Paper order observation'))
  assert.ok(!card.summary().includes('Start paper'))
  assert.ok(!card.summary().includes('Stop paper'))

  card.check()
  card.render()
  card.requests.at(-1)!.respond(status({ order_observation_latency_ms: 25.3 }))
  await card.settle()
  assert.ok(card.summary().includes('模拟订单观测延迟: 25.3 ms'))

  card.check()
  card.render()
  card.requests.at(-1)!.respond(status({ order_observation_latency_ms: -1 }))
  await card.settle()
  assert.ok(card.summary().includes('invalid_response'))

  card.check()
  card.render()
  card.requests.at(-1)!.respond(status({ session_id: 'another-session' }))
  await card.settle()
  assert.ok(card.summary().includes('invalid_response'))

  card.check()
  card.render()
  card.requests.at(-1)!.respond({ ...context, ok: false, code: 'unavailable' })
  await card.settle()
  assert.ok(card.summary().includes('unavailable'))
  card.unmount()

  const closing = harness()
  closing.check()
  closing.render()
  const inFlight = closing.requests[0]!
  assert.equal(inFlight.init.signal?.aborted, false)
  closing.unmount()
  assert.equal(inFlight.init.signal?.aborted, true, 'unmount aborts only the status request')
  inFlight.respond(status())
  await closing.settle()
  assert.equal(closing.writesAfterUnmount(), 0)
  assert.equal(closing.requests.length, 1, 'unmount cannot send Stop')
  console.log(
    'ok native-paper Client: observation-only GET, no controls or auto-poll, bounded status validation and unmount abort',
  )
} finally {
  globalThis.fetch = originalFetch
}
