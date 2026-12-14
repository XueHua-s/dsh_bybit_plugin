import assert from 'node:assert/strict'
import { Ajv } from 'ajv'
import { test } from 'vitest'
import { clientErrorCodes, nativeToolSchema } from '../src/native-tool-schema.js'

const names = [
  'HealthResponse',
  'MarketResponse',
  'OrderBookResponse',
  'LiquidationsResponse',
  'RecentTradesResponse',
  'VenueEvidenceResponse',
  'InstrumentMetadataResponse',
  'PaperStatus',
  'CommandResponse',
  'TestnetStatus',
  'TestnetCommand',
  'TestnetStrategyPlan',
  'TestnetStrategyReceipt',
] as const
const allowed = new Set(['type', 'const', 'enum', 'required', 'properties', 'additionalProperties', 'items', 'oneOf'])

test('native schemas expand only the official DSH subset and retain fixed closure', () => {
  const ajv = new Ajv({ strict: false })
  let dynamicMaps = 0
  function inspect(shape: Record<string, unknown>): void {
    for (const key of Object.keys(shape)) assert.ok(allowed.has(key), `unsupported DSH keyword: ${key}`)
    if (shape.type === 'object') {
      assert.equal(typeof shape.additionalProperties, 'boolean')
      if (shape.additionalProperties === true) {
        dynamicMaps++
        assert.deepEqual(shape.properties, {})
      }
      for (const value of Object.values(shape.properties as Record<string, Record<string, unknown>>)) inspect(value)
    }
    if (shape.type === 'array') inspect(shape.items as Record<string, unknown>)
    if (Array.isArray(shape.oneOf)) for (const value of shape.oneOf) inspect(value as Record<string, unknown>)
  }
  for (const name of names) {
    const shape = nativeToolSchema(name)
    inspect(shape)
    const validate = ajv.compile(shape)
    for (const value of [{}, { arbitrary: true }, [], null]) assert.equal(validate(value), false, name)
  }
  assert.equal(dynamicMaps, 2, 'only two SDK-validated Health per-symbol dictionaries are dynamic')
  assert.ok(clientErrorCodes.includes('capability_unavailable'))
  assert.equal(new Set(clientErrorCodes).size, clientErrorCodes.length)
})

test('generated nullable command fields, refusals and unknown states stay distinct', () => {
  const ajv = new Ajv({ strict: false })
  const command = ajv.compile(nativeToolSchema('CommandResponse'))
  const value = {
    command_id: 'command',
    session_id: 'session',
    native_client_order_id: 'native',
    state: 'reconciliation_required',
    cumulative_filled: '0',
  }
  assert.equal(command(value), true)
  assert.equal(command({ ...value, state: 'invented-success' }), false)
  assert.equal(command({ ...value, cumulative_filled: 0 }), false)
  assert.equal(command({ ...value, secret: 'never' }), false)
  const receipt = ajv.compile(nativeToolSchema('TestnetStrategyReceipt'))
  const refused = {
    native_request_id: 'native',
    command_id: null,
    command_state: null,
    cumulative_filled: null,
    session_id: 'session',
    request_id: 'request',
    outcome: 'refused',
    reason: null,
    reverse_entry: null,
  }
  assert.equal(receipt(refused), true)
  assert.equal(receipt({ ...refused, outcome: 'filled' }), false)
  assert.equal(receipt({ ...refused, command_id: {} }), false)
})
