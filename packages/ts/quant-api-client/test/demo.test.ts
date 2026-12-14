import { expect, test, vi } from 'vitest'
import { createDemoReadClient, createDemoControlClient, type NativeRiskObservation } from '../src/index.js'

const scope = { baseUrl: 'http://127.0.0.1:8769', sessionId: 'demo-fixture' }
const observation = 'synthetic-demo-observation-capability'
const control = 'synthetic-demo-control-capability'

test('legacy Demo control status stays absent and contradictory scope flags are rejected', async () => {
  const valid = {
    environment: 'demo',
    session_id: scope.sessionId,
    protected: true,
    generation: 1,
    private_stream_healthy: true,
    queued_events: 0,
    ready: true,
    reconciliation_complete: true,
    reconciliation_failed: false,
    reconciliation_latency_ms: 1,
    reconciliation_revision: 1,
    reconnects: 0,
  }
  const entry = {
    control_enabled: true,
    cancellation_enabled: false,
    mode: 'open',
    frozen: false,
    revision: 0,
    managed_pending: 2,
    outside_native_scope: 1,
    other_open_orders: null,
    latest_cancel_outcome: null,
    latest_cancel_reasons: [],
  }
  let value: unknown = valid
  const client = createDemoReadClient({
    ...scope,
    serviceCapability: () => observation,
    fetch: async (input) => {
      const url = new URL(new Request(input).url)
      expect(url.searchParams.get('include_entry_control')).toBe('true')
      expect(url.searchParams.size).toBe(1)
      return Response.json(value)
    },
  })
  try {
    expect(await client.status()).toMatchObject({ ok: true })
    value = { ...valid, entry_control: entry }
    expect(await client.status()).toMatchObject({ ok: true })
    for (value of [
      { ...valid, entry_control: { ...entry, frozen: true } },
      { ...valid, entry_control: { ...entry, control_enabled: false, cancellation_enabled: true } },
    ])
      expect(await client.status()).toMatchObject({ ok: false, code: 'invalid_response' })
  } finally {
    client.close()
  }
})

test('Demo risk binds current evidence to its environment/session and preserves unknown valuations', async () => {
  const now = Date.now()
  const clock = vi.spyOn(Date, 'now').mockReturnValue(now)
  const valid: NativeRiskObservation = {
    environment: 'demo',
    session_id: scope.sessionId,
    generation: 2,
    capture_time_ms: now,
    valuation_time_ms: now - 30_000,
    reconciliation_revision: 3,
    reconciliation_complete: true,
    protected: true,
    protection_reason: 'demo_observation_only',
    limits: null,
    exposure: null,
    events: [],
  }
  let value: unknown = valid
  const client = createDemoReadClient({
    ...scope,
    serviceCapability: () => observation,
    fetch: async (input) => {
      const request = new Request(input)
      expect(new URL(request.url).pathname).toBe('/api/v1/demo/risk')
      expect(request.headers.get('authorization')).toBe(`Bearer ${observation}`)
      return Response.json(value)
    },
  })
  try {
    expect(await client.risk()).toMatchObject({ ok: true, data: valid })
    for (value of [
      { ...valid, environment: 'testnet' },
      { ...valid, session_id: 'different' },
      { ...valid, valuation_time_ms: now - 30_001 },
      { ...valid, capture_time_ms: now + 1001 },
      { ...valid, capture_time_ms: now - 30_001, valuation_time_ms: now - 30_001 },
      { ...valid, exposure: undefined },
      { ...valid, token: 'untrusted-field' },
    ])
      expect(await client.risk()).toMatchObject({ ok: false, code: 'invalid_response' })
    value = { ...valid, valuation_time_ms: null, reconciliation_complete: false }
    expect(await client.risk()).toMatchObject({ ok: true, data: { exposure: null, valuation_time_ms: null } })
  } finally {
    client.close()
    clock.mockRestore()
  }
})

test('Demo control uses only its dedicated principal and binds the idempotent receipt', async () => {
  const receipt = {
    environment: 'demo',
    session_id: scope.sessionId,
    request_id: 'approved-call',
    action: 'stop',
    applied_revision: 2,
    entry_mode: 'stop',
    entry_revision: 2,
  }
  let value: unknown = receipt
  const sent: unknown[] = []
  const client = createDemoControlClient({
    ...scope,
    serviceCapability: () => control,
    fetch: async (input) => {
      const request = new Request(input)
      expect(request.method).toBe('POST')
      expect(new URL(request.url).pathname).toBe('/api/v1/demo/entry-control')
      expect(request.headers.get('authorization')).toBe(`Bearer ${control}`)
      sent.push(await request.json())
      return Response.json(value)
    },
  })
  try {
    expect(await client.changeEntry('stop', 'approved-call')).toMatchObject({ ok: true, data: receipt })
    expect(sent[0]).toEqual({
      environment: 'demo',
      session_id: scope.sessionId,
      request_id: 'approved-call',
      action: 'stop',
    })
    for (value of [
      { ...receipt, environment: 'testnet' },
      { ...receipt, session_id: 'different' },
      { ...receipt, request_id: 'other' },
      { ...receipt, action: 'freeze' },
      { ...receipt, entry_revision: 1 },
      { ...receipt, entry_mode: 'open' },
    ])
      expect(await client.changeEntry('stop', 'approved-call')).toMatchObject({
        ok: false,
        code: 'outcome_uncertain',
        cause: 'invalid_response',
      })
    const before = sent.length
    expect(await client.changeEntry('resume' as never, 'approved-call')).toMatchObject({
      ok: false,
      code: 'invalid_request',
    })
    expect(await client.changeEntry('stop', '..')).toMatchObject({ ok: false, code: 'invalid_request' })
    const abort = new AbortController()
    abort.abort()
    expect(await client.changeEntry('stop', 'approved-call', { signal: abort.signal })).toMatchObject({
      ok: false,
      code: 'cancelled',
    })
    expect(sent).toHaveLength(before)
  } finally {
    client.close()
  }
})

test('missing Demo principals and lost control responses never become success', async () => {
  let calls = 0
  const absent = createDemoControlClient({
    ...scope,
    fetch: async () => {
      calls++
      return Response.json({})
    },
  })
  expect(await absent.changeEntry('freeze', 'approved-call')).toMatchObject({
    ok: false,
    code: 'capability_unavailable',
  })
  expect(calls).toBe(0)
  absent.close()
  const denied = createDemoControlClient({
    ...scope,
    serviceCapability: () => observation,
    fetch: async () => Response.json({ detail: 'forbidden' }, { status: 403 }),
  })
  expect(await denied.changeEntry('freeze', 'approved-call')).toMatchObject({ ok: false, code: 'forbidden' })
  denied.close()
  const broken = createDemoControlClient({
    ...scope,
    serviceCapability: () => control,
    fetch: async () => {
      throw new TypeError('synthetic transport loss')
    },
  })
  expect(await broken.changeEntry('freeze', 'approved-call')).toMatchObject({
    ok: false,
    code: 'outcome_uncertain',
    recovery: { action: 'query_status' },
  })
  broken.close()
})

test('Demo read timeout is unavailable and dispatched control timeout stays uncertain', async () => {
  vi.useFakeTimers()
  const read = createDemoReadClient({
    ...scope,
    serviceCapability: () => observation,
    fetch: async () => new Promise<Response>(() => {}),
  })
  const write = createDemoControlClient({
    ...scope,
    serviceCapability: () => control,
    fetch: async () => new Promise<Response>(() => {}),
  })
  try {
    const pendingRead = expect(read.risk()).resolves.toMatchObject({ ok: false, code: 'timeout' })
    const pendingWrite = expect(write.changeEntry('freeze', 'approved-call')).resolves.toMatchObject({
      ok: false,
      code: 'outcome_uncertain',
      cause: 'timeout',
      recovery: { action: 'query_status' },
    })
    await vi.advanceTimersByTimeAsync(5001)
    await Promise.all([pendingRead, pendingWrite])
  } finally {
    read.close()
    write.close()
    vi.useRealTimers()
  }
})
