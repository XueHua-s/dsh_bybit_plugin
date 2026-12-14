import assert from 'node:assert/strict'
import { test } from 'vitest'
import { createTradingReadClient } from '../dist/index.js'
import type { TradingEvent, TradingReadStatus } from '../src/index.ts'

const capability = 'test-only-event-observer-capability'
const origin = 'http://127.0.0.1:8777'
const cursor = 'a'.repeat(32) + '.1'
const status: TradingReadStatus = {
  environment: 'demo',
  session_id: 'demo-fixture',
  generation: 1,
  ready: true,
  protected: true,
  private_stream_healthy: true,
  reconciliation_revision: 7,
  reconciliation_complete: true,
}
const event: TradingEvent = {
  cursor,
  kind: 'execution',
  state: 'TRADE',
  occurred_at_ms: 12000,
  command_id: null,
  client_order_id: null,
  venue_order_id: 'fixture-order',
  cumulative_filled: null,
}

function client(fetcher: typeof fetch) {
  return createTradingReadClient({
    baseUrl: origin,
    environment: 'demo',
    sessionId: status.session_id,
    serviceCapability: () => capability,
    fetch: fetcher,
  })
}

function frame(id: string, kind: string, data: unknown): string {
  return ['id: ' + id, 'event: ' + kind, 'data: ' + JSON.stringify(data), '', ''].join('\n')
}

function stream(chunks: string[]) {
  return new Response(
    new ReadableStream<Uint8Array>({
      start(controller) {
        const encoder = new TextEncoder()
        for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
        controller.close()
      },
    }),
    { headers: { 'content-type': 'text/event-stream; charset=utf-8' } },
  )
}

test('opens a bounded authenticated feed and validates split status and trade frames', async () => {
  const feed = client(async (value) => {
    assert.ok(value instanceof Request)
    assert.equal(value.url, origin + '/api/v1/events?after=0')
    assert.equal(value.headers.get('accept'), 'text/event-stream')
    assert.equal(value.headers.get('authorization'), 'Bearer ' + capability)
    assert.equal(value.redirect, 'manual')
    const message = frame('0', 'status', status) + ': keep-alive\n\n' + frame(cursor, 'trade', event)
    return stream([message.slice(0, 19), message.slice(19, 152), message.slice(152)])
  })
  const observed = []
  for await (const notice of feed.subscribe({ after: '0' })) observed.push(notice)
  assert.deepEqual(observed, [
    { type: 'status', cursor: '0', data: status },
    { type: 'trade', cursor, data: event },
  ])
  feed.close()
})

test('rejects scope mismatches, duplicate event IDs, overlong data and credential echoes', async () => {
  for (const [message, expected] of [
    [frame('0', 'status', { ...status, environment: 'mainnet' }), 'invalid_response'],
    [frame('0', 'status', { ...status, session_id: capability }), 'invalid_response'],
    [frame(cursor, 'status', status) + frame(cursor, 'trade', event), 'invalid_response'],
    [
      frame('0', 'status', status) + frame(cursor, 'trade', { ...event, venue_order_id: 'x'.repeat(4100) }),
      'response_too_large',
    ],
  ] as const) {
    const feed = client(async () => stream([message]))
    await assert.rejects(
      async () => {
        for await (const notice of feed.subscribe()) assert.equal(notice.type, 'status')
      },
      { message: expected },
    )
    feed.close()
  }
})

test('requires the last event cursor to match the page and rejects nonlocal origins', async () => {
  const feed = client(async () => Response.json({ status, events: [event], next_cursor: '0', has_more: false }))
  assert.deepEqual(await feed.events({ after: '0' }), { ok: false, status: 200, code: 'invalid_response' })
  assert.deepEqual(await feed.events({ after: 'invalid' }), { ok: false, code: 'invalid_request' })
  feed.close()
  assert.throws(
    () =>
      createTradingReadClient({
        baseUrl: 'http://example.test',
        environment: 'demo',
        sessionId: 'demo-fixture',
        serviceCapability: () => capability,
      }),
    { message: 'invalid_config' },
  )
})

test('closing the client releases a pending stream and rejects new subscriptions', async () => {
  let closed = false
  const feed = client(async () => {
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(frame('0', 'status', status)))
      },
      cancel() {
        closed = true
      },
    })
    return new Response(body, { headers: { 'content-type': 'text/event-stream' } })
  })
  const frames = feed.subscribe()[Symbol.asyncIterator]()
  assert.equal((await frames.next()).value?.type, 'status')
  const pending = frames.next()
  feed.close()
  await assert.rejects(pending, { message: 'closed' })
  assert.equal(closed, true)
  await assert.rejects(feed.subscribe().next(), { message: 'closed' })
})
