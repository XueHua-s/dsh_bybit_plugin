import { clientErrorCodes, nativeToolSchema } from '@bybit-quant/quant-api-client'
import { enumString, object } from './bybit-read-schema.js'

const ok = { type: 'boolean', const: true }
const failed = { type: 'boolean', const: false }
const status = { type: 'integer' }
const invalidArguments = object({ ok: failed, code: enumString(['invalid_arguments']) })
const clientFailure = (scope: Record<string, unknown>, localCodes: readonly string[] = []) =>
  object({ ...scope, ok: failed, code: enumString([...clientErrorCodes, ...localCodes]), status }, [
    ...Object.keys(scope),
    'ok',
    'code',
  ])
const success = (scope: Record<string, unknown>, data: Record<string, unknown>, statuses = [200]) =>
  object({ ...scope, ok, status: { type: 'integer', enum: statuses }, data })
const union = (...oneOf: Record<string, unknown>[]) => ({ oneOf })
const marketScope = {
  source: { type: 'string', const: 'quant-engine' },
  environment: { type: 'string', const: 'testnet' },
  category: { type: 'string', const: 'linear' },
  executionReady: { type: 'boolean', const: false },
}

/** Native public engine scope is not private-account or execution authority. */
export function engineToolOutput(
  name:
    | 'HealthResponse'
    | 'MarketResponse'
    | 'OrderBookResponse'
    | 'LiquidationsResponse'
    | 'RecentTradesResponse'
    | 'VenueEvidenceResponse'
    | 'InstrumentMetadataResponse',
) {
  const scope =
    name === 'InstrumentMetadataResponse' ? { ...marketScope, category: enumString(['linear', 'spot']) } : marketScope
  return union(
    success(scope, nativeToolSchema(name), name === 'HealthResponse' ? [200, 503] : [200]),
    clientFailure(scope, ['environment_mismatch']),
    invalidArguments,
  )
}

/** Testnet status, command and strategy projections retain their distinct generated DTOs. */
export function testnetToolOutput(kind: 'observation' | 'plan' | 'receipt' | 'submit') {
  const data =
    kind === 'observation'
      ? union(nativeToolSchema('TestnetStatus'), nativeToolSchema('TestnetCommand'))
      : nativeToolSchema(kind === 'plan' ? 'TestnetStrategyPlan' : 'TestnetStrategyReceipt')
  const branches = [
    success({}, data, kind === 'submit' ? [200, 202] : [200]),
    clientFailure({}, ['testnet_observation_disabled']),
    invalidArguments,
  ]
  if (kind === 'submit') {
    branches.push(
      object({ ok: failed, code: enumString(['testnet_cycle_not_authorized']) }),
      object({
        ok: failed,
        code: enumString(['testnet_request_already_pending', 'testnet_request_unconfirmed']),
        request_id: { type: 'string' },
      }),
    )
  }
  return union(...branches)
}

/** Mainnet proposal tools expose only the generated owner contract and bounded local failures. */
export function mainnetToolOutput(kind: 'plan' | 'receipt' | 'submit') {
  const data = nativeToolSchema(kind === 'plan' ? 'MainnetStrategyPlan' : 'MainnetStrategyReceipt')
  const branches = [
    success({}, data, kind === 'submit' ? [200, 202] : [200]),
    clientFailure({}, ['mainnet_observation_disabled']),
    invalidArguments,
  ]
  if (kind === 'submit') {
    branches.push(
      object({ ok: failed, code: enumString(['mainnet_cycle_not_authorized']) }),
      object({
        ok: failed,
        code: enumString(['mainnet_request_already_pending', 'mainnet_request_unconfirmed']),
        request_id: { type: 'string' },
      }),
    )
  }
  return union(...branches)
}

const paperScope = {
  source: { type: 'string', const: 'quant-engine-paper' },
  environment: { type: 'string', const: 'internal_paper' },
  synthetic: { type: 'boolean', const: true },
  configured: { type: 'boolean' },
  control_enabled: { type: 'boolean' },
}

/** Acknowledged paper commands and uncertain mutations are separate outcomes. */
export function paperToolOutput(kind: 'status' | 'start' | 'stop' | 'submit' | 'request') {
  const branches = [
    success(
      paperScope,
      nativeToolSchema(kind === 'submit' || kind === 'request' ? 'CommandResponse' : 'PaperStatus'),
      kind === 'submit' ? [202] : [200],
    ),
    clientFailure(paperScope, ['paper_disabled', 'control_disabled', 'invalid_arguments']),
    invalidArguments,
  ]
  if (kind === 'start' || kind === 'stop' || kind === 'submit') {
    const recovery =
      kind === 'submit'
        ? object({ action: enumString(['query_request']), request_id: { type: 'string' } })
        : object({ action: enumString(['query_status']) })
    branches.push(
      object({
        ...paperScope,
        ok: failed,
        code: enumString(['outcome_uncertain']),
        cause: enumString(clientErrorCodes),
        recovery,
      }),
    )
  }
  return union(...branches)
}
