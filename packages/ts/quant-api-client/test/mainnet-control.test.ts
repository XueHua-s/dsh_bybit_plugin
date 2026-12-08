import { expect, test } from 'vitest'
import { createMainnetControlClient, type MainnetPositionExitPreview } from '../src/index.js'

test('binds conditional approval to the requested exact price and server-reviewed trigger', async () => {
  const sessionId = 'mainnet-fixture'
  const requestId = 'position-exit-fixture'
  const input = {
    symbol: 'BTCUSDT',
    quantity: '0.0010',
    limit_price: '9899.90',
    condition: { action: 'stop_loss', trigger_price: '09900.0' },
  } as const
  const condition = {
    action: 'stop_loss',
    trigger_price: '9900',
    trigger_basis: 'LastPrice',
    trigger_direction: 'fall',
    time_in_force: 'GTC',
  } as const
  const preview: MainnetPositionExitPreview = {
    environment: 'mainnet',
    session_id: sessionId,
    account_ref: 'fixture-account',
    request_id: requestId,
    generation: 1,
    reconciliation_revision: 2,
    approval_expires_at_ms: Date.now() + 30_000,
    preview_digest: 'a'.repeat(64),
    symbol: 'BTCUSDT',
    side: 'sell',
    quantity: '0.001',
    position_quantity: '0.002',
    limit_price: '9899.9',
    condition,
  }
  let value: unknown = preview
  const client = createMainnetControlClient({
    baseUrl: 'http://127.0.0.1:8767',
    sessionId,
    serviceCapability: () => 'synthetic-mainnet-control-capability',
    fetch: async (inputRequest) => {
      const request = new Request(inputRequest)
      expect(new URL(request.url).pathname).toBe('/api/v1/mainnet/position-exit/prepare')
      expect(await request.json()).toEqual({
        ...input,
        environment: 'mainnet',
        session_id: sessionId,
        request_id: requestId,
      })
      return Response.json(value)
    },
  })
  try {
    expect(await client.prepareExit(requestId, input)).toMatchObject({ ok: true, data: preview })
    for (value of [
      { ...preview, condition: undefined },
      { ...preview, condition: { ...condition, action: 'take_profit' } },
      { ...preview, condition: { ...condition, trigger_direction: 'rise' } },
      { ...preview, condition: { ...condition, trigger_basis: 'MarkPrice' } },
      { ...preview, condition: { ...condition, trigger_price: '9900.01' } },
    ]) {
      expect(await client.prepareExit(requestId, input)).toMatchObject({ ok: false, code: 'invalid_response' })
    }
  } finally {
    client.close()
  }
})
