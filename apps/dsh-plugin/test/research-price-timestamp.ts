import assert from 'node:assert/strict'
import { rmSync } from 'node:fs'
import { record } from '../dist/lib/research-team-contract.js'
import {
  agentErrors,
  broker,
  directory,
  fetchErrors,
  mount,
  originalFetch,
  request,
  startTool,
  statusTool,
  waitForTerminal,
} from './research-team-fixture.ts'

const realNow = Date.now
let now = realNow()
Date.now = () => now
const fixtureFetch = globalThis.fetch
let price = 70000
let tickerCalls = 0
let moveOnTicker = 0
let moveTo = 0
let failTicker = false
let failInstrument = false
let delayCandles = false
const received: number[] = []
globalThis.fetch = async (input, init) => {
  const http = new Request(input instanceof Request ? input.clone() : input, init)
  const url = new URL(http.url)
  if (url.origin === 'https://api-testnet.bybit.com' && url.pathname === '/v5/market/tickers') {
    tickerCalls += 1
    if (failTicker) return Response.json({ retCode: 0, result: {} }, { status: 503 })
    const response = await fixtureFetch(input, init)
    const body = record(await response.json())
    const list = record(body.result).list
    assert.ok(Array.isArray(list))
    const ticker = record(list[0])
    Object.assign(ticker, { lastPrice: String(price), bid1Price: String(price - 0.1), ask1Price: String(price + 0.1) })
    if (tickerCalls === moveOnTicker) now = moveTo
    received.push(now)
    return Response.json(body)
  }
  if (
    url.origin === 'https://api-testnet.bybit.com' &&
    url.pathname === '/v5/market/instruments-info' &&
    url.searchParams.has('symbol') &&
    failInstrument
  )
    return Response.json({}, { status: 503 })
  const response = await fixtureFetch(input, init)
  if (url.origin === 'https://api-testnet.bybit.com' && url.pathname === '/v5/market/kline' && delayCandles)
    now += 300_000
  return response
}
const host = mount()
async function run() {
  const started = await host.call(startTool, request)
  assert.equal(started.ok, true)
  return waitForTerminal(host.call, started.jobId)
}
try {
  const initial = await run()
  assert.equal(
    initial.state,
    'completed',
    JSON.stringify({
      reason: initial.reason,
      agentErrors,
      fetchErrors: fetchErrors.map((error) => (error instanceof Error ? error.message : String(error))),
      tickerCalls,
    }),
  )
  const original = record(initial.frozen_research)
  const criterion = record(record(initial.thesis_challenge).criterion)
  const cutoff = Number(criterion.observe_until_ms)
  assert.equal(record(initial.snapshot).dataTimestamp, received.at(-1))
  assert.equal(record(record(record(initial.snapshot).facts).market).priceObservedAt, received.at(-1))

  // Discovery completes at cutoff - 1; a different detail price is received at cutoff + 1.
  now = cutoff - 1
  price = 69500
  moveOnTicker = tickerCalls + 2
  moveTo = cutoff + 1
  const boundary = await run()
  assert.equal(boundary.state, 'completed')
  assert.equal(record(boundary.snapshot).referencePrice, 69500)
  assert.equal(record(boundary.snapshot).dataTimestamp, cutoff + 1)
  const expired = await host.call(statusTool, { jobId: initial.jobId })
  assert.equal(record(expired.thesis_review).outcome, 'expired_unknown')

  // The universe is now cached. A detail quote still carries its own receipt time.
  const beforeCached = tickerCalls
  now = cutoff + 5
  price = 70000
  const cached = await run()
  assert.equal(cached.state, 'completed')
  assert.equal(tickerCalls, beforeCached + 1)
  assert.equal(record(cached.snapshot).dataTimestamp, now)
  assert.equal(record(cached.snapshot).referencePrice, 70000)
  assert.equal(record((await host.call(statusTool, { jobId: initial.jobId })).thesis_review).outcome, 'expired_unknown')

  const nextCriterion = record(record(cached.thesis_challenge).criterion)
  now = Number(nextCriterion.due_at_ms) - 1
  price = 69500
  const early = await run()
  assert.equal(early.state, 'completed')
  assert.equal(record((await host.call(statusTool, { jobId: cached.jobId })).thesis_review).outcome, 'pending')
  now = Number(nextCriterion.due_at_ms) + 1
  const due = await run()
  assert.equal(due.state, 'completed')
  const resolved = record((await host.call(statusTool, { jobId: cached.jobId })).thesis_review)
  assert.equal(resolved.outcome, 'invalidated')
  assert.equal(record(resolved.observation).observed_at_ms, now)
  assert.equal(record(resolved.observation).source_job_id, due.jobId)

  // Optional instrument evidence may fail without moving the successful quote's timestamp.
  now += 10
  failInstrument = true
  const partial = await run()
  assert.equal(partial.state, 'completed')
  assert.equal(record(partial.snapshot).dataTimestamp, received.at(-1))
  failInstrument = false
  now += 10
  failTicker = true
  const unavailable = await run()
  assert.equal(unavailable.state, 'failed')
  assert.equal(unavailable.reason, 'source_unavailable')
  assert.equal(unavailable.snapshot, null)
  failTicker = false
  now += 10
  delayCandles = true
  const stale = await run()
  assert.equal(stale.state, 'failed')
  assert.equal(stale.reason, 'source_unavailable')
  assert.equal(stale.snapshot, null)
  assert.equal(record((await host.call(statusTool, { jobId: initial.jobId })).thesis_review).outcome, 'expired_unknown')
  assert.ok(Number(original.frozen_at_ms) < cutoff)
  assert.deepEqual(agentErrors, [])
  assert.deepEqual(fetchErrors, [])
  console.log(
    'ok normal Host binds price and ticker receipt time across cutoff/due ±1 ms, cached discovery, optional failures and stale detail completion',
  )
} finally {
  Date.now = realNow
  globalThis.fetch = fixtureFetch
  await host.dispose()
  await broker.close()
  globalThis.fetch = originalFetch
  rmSync(directory, { recursive: true, force: true })
}
