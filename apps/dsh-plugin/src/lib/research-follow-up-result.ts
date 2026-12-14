import type { ScheduledResearchReview } from '@bybit-quant/quant-api-client'
import { completeSignedFeedback, readCohortReturn, type ResearchFollowUp } from './research-follow-up.js'
import {
  compareResearchDecimals,
  readForecastComparison,
  record,
  scheduledForecastError,
  type ForecastErrorComparison,
} from './research-team-contract.js'

const SHA256 = /^[a-f0-9]{64}$/u
const MAX_CLOCK = 8.64e15
type Check = ResearchFollowUp['check']
type Observation =
  | { kind: 'forecast'; comparison: ForecastErrorComparison }
  | { kind: 'signed_coverage'; attributed_closures: number; count_is_complete: boolean }
  | { kind: 'cohort_return'; closed_positions: number; net_return_bps: string }
type Outcome = 'met' | 'not_met'

export type ResearchFollowUpResult = {
  outcome: Outcome
  observed_evidence_sha256: string
  observed_window_end_ms: number
  observed_recorded_at_ms: number
  checked_at_ms: number
  observation: Observation
}

export type ResearchFollowUpResultView = ResearchFollowUpResult | { outcome: 'unavailable' }

function decision(check: Check, observation: Observation): Outcome | undefined {
  if (check.kind === 'forecast' && observation.kind === 'forecast') {
    if (observation.comparison.samples !== check.paired_samples) return undefined
    return observation.comparison.relation === check.target_mae_relation ? 'met' : 'not_met'
  }
  if (check.kind === 'signed_coverage' && observation.kind === 'signed_coverage') {
    if (observation.attributed_closures >= check.minimum_attributed_closures) return 'met'
    return observation.count_is_complete ? 'not_met' : undefined
  }
  if (check.kind === 'cohort_return' && observation.kind === 'cohort_return') {
    if (observation.closed_positions < check.minimum_closed_positions) return undefined
    return compareResearchDecimals(observation.net_return_bps, check.minimum_net_return_bps) >= 0 ? 'met' : 'not_met'
  }
  return undefined
}

function observe(review: ScheduledResearchReview, check: Check): Observation | undefined {
  if (review.window_end_ms < check.not_before_end_ms) return undefined
  if (check.kind === 'forecast') {
    if (review.model_version_sha256 !== check.model_version_sha256) return undefined
    return { kind: 'forecast', comparison: scheduledForecastError(review) }
  }
  const signed = completeSignedFeedback(review)
  if (signed === undefined) return undefined
  if (check.kind === 'signed_coverage') {
    return {
      kind: 'signed_coverage',
      attributed_closures: signed.cohorts.reduce((total, cohort) => total + cohort.closed_positions, 0),
      count_is_complete: signed.total_cohorts === signed.cohorts.length,
    }
  }
  if (signed.covered_ms !== check.window_ms) return undefined
  const matches = signed.cohorts.filter(
    (cohort) =>
      cohort.strategy.strategy_id === check.strategy_id &&
      cohort.strategy.version === check.version &&
      cohort.evaluation_ref === check.evaluation_ref &&
      cohort.opening_regime === check.opening_regime,
  )
  const cohort = matches[0]
  if (cohort === undefined || matches.length !== 1 || cohort.net_return_bps === null) return undefined
  return { kind: 'cohort_return', closed_positions: cohort.closed_positions, net_return_bps: cohort.net_return_bps }
}

/** Judge complete observations only. Undefined keeps the original check pending. */
export function assessFollowUp(
  review: ScheduledResearchReview,
  followUp: ResearchFollowUp,
  now: number,
): ResearchFollowUpResult | undefined {
  if (
    review.window_end_ms >= review.ready_at_ms ||
    review.ready_at_ms > review.recorded_at_ms ||
    review.recorded_at_ms > now ||
    now >= review.valid_until_ms
  )
    return undefined
  const observation = observe(review, followUp.check)
  if (observation === undefined) return undefined
  const outcome = decision(followUp.check, observation)
  if (outcome === undefined) return undefined
  return {
    outcome,
    observed_evidence_sha256: review.evidence_sha256,
    observed_window_end_ms: review.window_end_ms,
    observed_recorded_at_ms: review.recorded_at_ms,
    checked_at_ms: now,
    observation,
  }
}

function integer(value: unknown, minimum: number, maximum = Number.MAX_SAFE_INTEGER): number {
  if (typeof value !== 'number' || !Number.isSafeInteger(value) || value < minimum || value > maximum)
    throw new Error('invalid_follow_up_result')
  return value
}

function readObservation(value: unknown): Observation {
  const observed = record(value)
  switch (observed.kind) {
    case 'forecast':
      return { kind: 'forecast', comparison: readForecastComparison(observed.comparison) }
    case 'signed_coverage':
      if (typeof observed.count_is_complete !== 'boolean') throw new Error('invalid_follow_up_result')
      return {
        kind: observed.kind,
        attributed_closures: integer(observed.attributed_closures, 0),
        count_is_complete: observed.count_is_complete,
      }
    case 'cohort_return':
      return {
        kind: observed.kind,
        closed_positions: integer(observed.closed_positions, 0),
        net_return_bps: readCohortReturn(observed.net_return_bps),
      }
    default:
      throw new Error('invalid_follow_up_result')
  }
}

export function readFollowUpResult(value: unknown, followUp: ResearchFollowUp): ResearchFollowUpResult {
  const result = record(value)
  const { observed_evidence_sha256 } = result
  if (typeof observed_evidence_sha256 !== 'string' || !SHA256.test(observed_evidence_sha256))
    throw new Error('invalid_follow_up_result')
  const observed_window_end_ms = integer(result.observed_window_end_ms, followUp.check.not_before_end_ms, MAX_CLOCK)
  const observed_recorded_at_ms = integer(result.observed_recorded_at_ms, observed_window_end_ms + 1, MAX_CLOCK)
  const observation = readObservation(result.observation)
  const outcome = decision(followUp.check, observation)
  if (outcome === undefined || outcome !== result.outcome) throw new Error('invalid_follow_up_result')
  return {
    outcome,
    observed_evidence_sha256,
    observed_window_end_ms,
    observed_recorded_at_ms,
    checked_at_ms: integer(result.checked_at_ms, observed_recorded_at_ms, MAX_CLOCK),
    observation,
  }
}
