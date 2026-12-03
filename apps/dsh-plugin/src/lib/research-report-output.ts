import { REPORT_FIELDS, PROPOSAL_FIELDS, RESEARCH_ROLES } from './research-team-contract.js'
import { forecastComparisonOutput, followUpOutput, reviewedFollowUpOutput } from './research-follow-up-output.js'
import {
  array,
  boolean,
  choices,
  integer,
  literal,
  nullable,
  number,
  object,
  sha256,
  text,
  timestamp,
} from './ai-research-schema.js'

export const researchInstrumentOutput = object({
  symbol: { ...text, pattern: '^[A-Z0-9]{1,24}USDT$' },
  category: choices(['linear', 'spot']),
})
export const researchModelOutput = object(
  { provider: { ...text, minLength: 1 }, model: { ...text, minLength: 1 }, reasoningEffort: text },
  ['provider', 'model'],
)
export const researchProposalOutput = object({
  ...PROPOSAL_FIELDS.properties,
  instrument_id: text,
  expiry: timestamp,
  data_timestamp: timestamp,
})
export const analystOutput = object(
  {
    role: choices(RESEARCH_ROLES),
    ...REPORT_FIELDS.properties,
    scheduled_review_sha256: sha256,
    forecast_comparison: forecastComparisonOutput,
    research_follow_up: followUpOutput,
    reviewed_follow_up: reviewedFollowUpOutput,
  },
  ['role', ...REPORT_FIELDS.required],
)
const criterion = object({
  metric: choices(['price_return_bps', 'absolute_price_return_bps']),
  comparator: choices(['lte', 'gte']),
  threshold_bps: number,
  horizon_hours: { type: 'integer', enum: [1, 4, 24] },
  due_at_ms: timestamp,
  observe_until_ms: timestamp,
})
export const thesisChallengeOutput = object({
  proposal_sha256: sha256,
  evidence_sha256: sha256,
  counter_case: text,
  evidence_ids: array(text),
  criterion,
})
export const frozenSummaryFields = {
  version: literal('research-thesis-v1'),
  frozen_at_ms: timestamp,
  proposal_sha256: sha256,
  evidence_sha256: sha256,
  evidence_ids: array(text),
}
const observation = object({
  source_job_id: { ...text, pattern: '^[0-9a-f-]{36}$' },
  snapshot_sha256: sha256,
  observed_at_ms: timestamp,
  reference_price: number,
  observed_price: number,
  price_return_bps: number,
  cash_return_bps: literal(0),
  passive_long_gross_return_bps: number,
  hypothetical_proposal_gross_return_bps: number,
  actual_costs_bps: { type: 'null' },
  actual_strategy_net_return_bps: { type: 'null' },
})
export const thesisReviewOutput = object(
  {
    frozen: object(frozenSummaryFields),
    challenge: nullable(thesisChallengeOutput),
    outcome: choices(['pending', 'expired_unknown', 'invalidated', 'not_invalidated', 'unavailable']),
    observation,
  },
  ['frozen', 'challenge', 'outcome'],
)
export const roleActivityOutput = object({
  version: literal('research-role-activity-v1'),
  roles: array(
    object({
      role: choices([...RESEARCH_ROLES, 'portfolio', 'challenge']),
      state: choices(['not_started', 'running', 'finished']),
      turns: { ...integer, minimum: 0, maximum: 255 },
      submissions: { ...integer, minimum: 0, maximum: 255 },
      accepted: { ...integer, minimum: 0, maximum: 1 },
      rejected: { ...integer, minimum: 0, maximum: 255 },
      capped: boolean,
    }),
  ),
})
