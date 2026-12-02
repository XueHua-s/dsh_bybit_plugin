import type { ScheduledResearchReview } from '@bybit-quant/quant-api-client'
import { MAX_RESEARCH_FOLLOW_UP_OPTIONS, MAX_RESEARCH_FOLLOW_UP_REASON, record } from './research-team-contract.js'
import { normalizeUntrustedText } from './trust.js'

const HOUR_MS = 3_600_000
const MAX_CLOCK = 8.64e15
const SHA256 = /^[a-f0-9]{64}$/u
const EVALUATION = /^sha256:[a-f0-9]{64}$/u
const STRATEGY = /^[a-z0-9][a-z0-9._-]{0,63}$/u
const VERSION = /^(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)(?:-[0-9A-Za-z.-]+)?$/u
const RETURN_BPS = /^-?[0-9]{1,40}(?:\.[0-9]{1,18})?$/u
const REGIMES = ['trend_up', 'trend_down', 'range', 'volatile', 'low_volatility', 'breakout'] as const
type OpeningRegime = (typeof REGIMES)[number]

type ForecastCheck = {
  kind: 'forecast'
  not_before_end_ms: number
  model_version_sha256: string
  paired_samples: number
  target_mae_relation: 'lower'
}

type CoverageCheck = {
  kind: 'signed_coverage'
  not_before_end_ms: number
  coverage: 'complete'
  minimum_attributed_closures: 1
}

type CohortCheck = {
  kind: 'cohort_return'
  not_before_end_ms: number
  coverage: 'complete'
  window_ms: number
  strategy_id: string
  version: string
  evaluation_ref: string
  opening_regime: OpeningRegime
  minimum_closed_positions: number
  minimum_net_return_bps: string
}

type FollowUpCheck = ForecastCheck | CoverageCheck | CohortCheck
export type ResearchFollowUpOption = { option_id: number; check: FollowUpCheck }
export type ResearchFollowUp = ResearchFollowUpOption & { reason: string }

function integer(value: unknown, minimum: number, maximum: number): number {
  if (typeof value !== 'number' || !Number.isSafeInteger(value) || value < minimum || value > maximum)
    throw new Error('invalid_research_follow_up')
  return value
}

function matched(value: unknown, pattern: RegExp, maximum?: number): string {
  if (typeof value !== 'string' || (maximum !== undefined && value.length > maximum) || !pattern.test(value))
    throw new Error('invalid_research_follow_up')
  return value
}

function regime(value: unknown): OpeningRegime {
  const found = REGIMES.find((name) => name === value)
  if (found === undefined) throw new Error('invalid_research_follow_up')
  return found
}

export function completeSignedFeedback(review: ScheduledResearchReview) {
  const signed = review.testnet_feedback
  return signed !== null &&
    signed.coverage === 'complete' &&
    signed.unattributed_closures === 0 &&
    signed.gap_count === 0 &&
    signed.covered_ms === review.window_end_ms - signed.start_ms
    ? signed
    : undefined
}

export function readCohortReturn(value: unknown): string {
  return matched(value, RETURN_BPS)
}

/** Offer comparisons on the same frozen fit or on a comparable signed cohort. */
export function scheduledFollowUpOptions(review: ScheduledResearchReview): ResearchFollowUpOption[] {
  const end = review.window_end_ms
  const samples = review.forecast.samples
  const cadence = review.valid_until_ms - review.ready_at_ms
  const firstEligibleEntry = Math.ceil(review.ready_at_ms / HOUR_MS) * HOUR_MS
  const forecast: ForecastCheck = {
    kind: 'forecast',
    not_before_end_ms: integer(firstEligibleEntry + samples * HOUR_MS, end + 1, MAX_CLOCK),
    model_version_sha256: review.model_version_sha256,
    paired_samples: samples,
    target_mae_relation: 'lower',
  }
  const signed = completeSignedFeedback(review)
  const cohorts: CohortCheck[] = []
  if (signed !== undefined) {
    for (const cohort of signed.cohorts.slice(0, MAX_RESEARCH_FOLLOW_UP_OPTIONS - 1)) {
      if (
        cohort.stability === 'insufficient_evidence' ||
        cohort.net_return_bps === null ||
        cohort.prior_net_return_bps === null ||
        Math.min(cohort.closed_positions, cohort.prior_closed_positions) < 2
      )
        continue
      const window = signed.covered_ms
      cohorts.push({
        kind: 'cohort_return',
        not_before_end_ms: integer(end + window, end + 1, MAX_CLOCK),
        coverage: 'complete',
        window_ms: window,
        ...cohort.strategy,
        evaluation_ref: cohort.evaluation_ref,
        opening_regime: regime(cohort.opening_regime),
        minimum_closed_positions: Math.max(cohort.closed_positions, cohort.prior_closed_positions),
        minimum_net_return_bps:
          cohort.stability === 'deteriorating' ? cohort.prior_net_return_bps : cohort.net_return_bps,
      })
    }
  }
  const coverage: CoverageCheck = {
    kind: 'signed_coverage',
    not_before_end_ms: integer(end + cadence, end + 1, MAX_CLOCK),
    coverage: 'complete',
    minimum_attributed_closures: 1,
  }
  const checks: FollowUpCheck[] = [forecast, ...(cohorts.length === 0 ? [coverage] : cohorts)]
  return checks.map((check, index) => ({ option_id: index + 1, check }))
}

function readCheck(value: unknown, windowEndMs: number): FollowUpCheck {
  const check = record(value)
  const not_before_end_ms = integer(check.not_before_end_ms, windowEndMs + 1, MAX_CLOCK)
  switch (check.kind) {
    case 'forecast':
      if (check.target_mae_relation !== 'lower') throw new Error('invalid_research_follow_up')
      return {
        kind: check.kind,
        not_before_end_ms,
        model_version_sha256: matched(check.model_version_sha256, SHA256),
        paired_samples: integer(check.paired_samples, 1, Number.MAX_SAFE_INTEGER),
        target_mae_relation: 'lower',
      }
    case 'signed_coverage':
      if (check.coverage !== 'complete' || check.minimum_attributed_closures !== 1)
        throw new Error('invalid_research_follow_up')
      return { kind: check.kind, not_before_end_ms, coverage: 'complete', minimum_attributed_closures: 1 }
    case 'cohort_return': {
      if (check.coverage !== 'complete') throw new Error('invalid_research_follow_up')
      const window_ms = integer(check.window_ms, 1, not_before_end_ms - windowEndMs)
      return {
        kind: check.kind,
        not_before_end_ms,
        coverage: 'complete',
        window_ms,
        strategy_id: matched(check.strategy_id, STRATEGY),
        version: matched(check.version, VERSION, 64),
        evaluation_ref: matched(check.evaluation_ref, EVALUATION),
        opening_regime: regime(check.opening_regime),
        minimum_closed_positions: integer(check.minimum_closed_positions, 2, 2 ** 31 - 1),
        minimum_net_return_bps: readCohortReturn(check.minimum_net_return_bps),
      }
    }
    default:
      throw new Error('invalid_research_follow_up')
  }
}

export function readResearchFollowUp(value: unknown, windowEndMs: number): ResearchFollowUp {
  const followUp = record(value)
  return {
    option_id: integer(followUp.option_id, 1, MAX_RESEARCH_FOLLOW_UP_OPTIONS),
    check: readCheck(followUp.check, windowEndMs),
    reason: normalizeUntrustedText(followUp.reason, MAX_RESEARCH_FOLLOW_UP_REASON),
  }
}
