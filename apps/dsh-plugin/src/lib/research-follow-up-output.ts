import {
  array,
  boolean,
  choices,
  id,
  integer,
  literal,
  object,
  sha256,
  text,
  timestamp,
  union,
} from './ai-research-schema.js'

export const forecastComparisonOutput = object({
  samples: { ...integer, minimum: 1 },
  model_mae_bps: { ...text, pattern: '^[0-9]{1,28}(?:\\.[0-9]{1,36})?$' },
  baseline_mae_bps: { ...text, pattern: '^[0-9]{1,28}(?:\\.[0-9]{1,36})?$' },
  relation: choices(['lower', 'equal', 'higher']),
})
const returnBps = { ...text, pattern: '^-?[0-9]{1,40}(?:\\.[0-9]{1,18})?$' }
export const followUpCheckOutput = union(
  object({
    kind: literal('forecast'),
    not_before_end_ms: timestamp,
    model_version_sha256: sha256,
    paired_samples: { ...integer, minimum: 1 },
    target_mae_relation: literal('lower'),
  }),
  object({
    kind: literal('signed_coverage'),
    not_before_end_ms: timestamp,
    coverage: literal('complete'),
    minimum_attributed_closures: literal(1),
  }),
  object({
    kind: literal('cohort_return'),
    not_before_end_ms: timestamp,
    coverage: literal('complete'),
    window_ms: { ...integer, minimum: 1 },
    strategy_id: text,
    version: text,
    evaluation_ref: text,
    opening_regime: choices(['trend_up', 'trend_down', 'range', 'volatile', 'low_volatility', 'breakout']),
    minimum_closed_positions: { ...integer, minimum: 2 },
    minimum_net_return_bps: returnBps,
  }),
)
export const followUpOutput = object({
  option_id: { ...integer, minimum: 1, maximum: 7 },
  check: followUpCheckOutput,
  reason: text,
})
export const followUpResultOutput = object({
  outcome: choices(['met', 'not_met']),
  observed_evidence_sha256: sha256,
  observed_window_end_ms: timestamp,
  observed_recorded_at_ms: timestamp,
  checked_at_ms: timestamp,
  observation: union(
    object({ kind: literal('forecast'), comparison: forecastComparisonOutput }),
    object({
      kind: literal('signed_coverage'),
      attributed_closures: { ...integer, minimum: 0 },
      count_is_complete: boolean,
    }),
    object({ kind: literal('cohort_return'), closed_positions: { ...integer, minimum: 0 }, net_return_bps: returnBps }),
  ),
})
export const followUpResultViewOutput = union(followUpResultOutput, object({ outcome: literal('unavailable') }))
export const citationFields = {
  source_job_id: id,
  result_record_sha256: sha256,
  observed_evidence_sha256: sha256,
  outcome: choices(['met', 'not_met']),
}
export const reviewedFollowUpOutput = object({ ...citationFields, implication: text })
export const verifiedFollowUpsOutput = array(
  object({
    citation: object(citationFields),
    plan_evidence_sha256: sha256,
    plan_window_end_ms: timestamp,
    check: followUpCheckOutput,
    result: followUpResultOutput,
  }),
)
