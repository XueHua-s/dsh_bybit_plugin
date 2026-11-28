import { researchSchema, strategyResponseShape } from '@bybit-quant/quant-api-client'
import { enumString, object } from './bybit-read-schema.js'

export const replayReferenceFields = {
  strategy_id: { type: 'string', minLength: 1, maxLength: 64, pattern: '^[a-z0-9][a-z0-9._-]{0,63}$' },
  version: {
    type: 'string',
    minLength: 5,
    maxLength: 64,
    description: 'Exact installed version from quant_list_strategies.',
  },
}
export const strategyDatasetField = {
  type: 'string',
  pattern: '^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,95}$',
  description: 'Archive version returned by quant_list_strategies.',
}

export const selectedReasons = ['highest_validated_score', 'cooldown_or_hysteresis'] as const
export const abstentionReasons = [
  'insufficient_regime_evidence',
  'stale_evaluation_evidence',
  'no_validated_strategy',
  'score_below_minimum',
  'selection_clock_reversed',
] as const
const errorCodes = [
  'invalid_arguments',
  'invalid_config',
  'invalid_symbol',
  'closed',
  'cancelled',
  'timeout',
  'network_error',
  'redirect_rejected',
  'response_too_large',
  'invalid_response',
  'not_found',
  'unavailable',
  'http_error',
  'authentication_required',
  'forbidden',
  'conflict',
  'invalid_request',
  'capability_unavailable',
  'testnet_observation_disabled',
  'environment_mismatch',
] as const
type Response = 'StrategyCatalog' | 'StrategyDetail' | 'StrategyStudy'

function successful(data: Record<string, unknown>) {
  return object({ ok: { type: 'boolean', const: true }, data })
}

const error = object({ ok: { type: 'boolean', const: false }, code: enumString(errorCodes) })

export function researchToolOutput(response: Response) {
  return { oneOf: [successful(strategyResponseShape(response)), error] }
}

export function labToolOutput() {
  return { oneOf: [successful(researchSchema('LabReport')), error] }
}

const string = { type: 'string' }
const nullableString = { oneOf: [string, { type: 'null' }] }
export const selectionOutput = {
  oneOf: [
    error,
    successful(
      object({
        symbol: string,
        environment: enumString(['testnet']),
        advisory: { type: 'boolean', const: true },
        outcome: enumString(['selected', 'retained', 'abstain']),
        asOfMs: { type: 'integer' },
        windowEndMs: { type: 'integer' },
        candleSha256: string,
        regime: enumString(['trend_up', 'trend_down', 'range', 'volatile', 'unknown']),
        reason: enumString([...selectedReasons, ...abstentionReasons]),
        strategyId: nullableString,
        version: nullableString,
        evaluationRef: nullableString,
      }),
    ),
  ],
}
