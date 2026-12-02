import type { ScheduledResearchReview } from '@bybit-quant/quant-api-client'
import { normalizeUntrustedText } from './trust.js'
import type { Category } from './bybit-types.js'
import type { SentimentEvidence } from './sentiment-evidence.js'
import type { RepositoryEvidence } from './repository-evidence.js'
import type { ResearchFollowUp, ResearchFollowUpOption } from './research-follow-up.js'
import type { VerifiedFollowUpCitation, VerifiedFollowUpEvidence } from './research-follow-up-evidence.js'

export const RESEARCH_ROLES = ['market', 'technical', 'sentiment', 'strategy', 'bull', 'bear', 'risk'] as const
export type ResearchRole = (typeof RESEARCH_ROLES)[number]
export type TeamRole = ResearchRole | 'portfolio'
const EVIDENCE_KEYS = ['market', 'technical', 'sentiment', 'strategy', 'risk'] as const
type EvidenceKey = (typeof EVIDENCE_KEYS)[number]
const PRIMARY_EVIDENCE: Partial<Record<ResearchRole, EvidenceKey>> = {
  market: 'market',
  technical: 'technical',
  sentiment: 'sentiment',
  strategy: 'strategy',
  risk: 'risk',
}

export function primaryResearchEvidence(role: TeamRole): EvidenceKey | undefined {
  return role === 'portfolio' ? undefined : PRIMARY_EVIDENCE[role]
}

export function availableResearchEvidence(snapshot: ResearchSnapshot): EvidenceKey[] {
  return EVIDENCE_KEYS.filter((key) => snapshot.facts[key] !== null)
}
const STANCES = ['bullish', 'bearish', 'neutral', 'unavailable'] as const
const REGIMES = ['trend_up', 'trend_down', 'range', 'volatile', 'unknown'] as const
const DIRECTIONS = ['long', 'short', 'flat'] as const
const FORECAST_MAE_RELATIONS = ['lower', 'equal', 'higher'] as const
const NONNEGATIVE_DECIMAL = /^[0-9]{1,28}(?:\.[0-9]{1,36})?$/u

export const SUBMIT_RESEARCH_TOOL = 'quant_submit_research_report'
export const SUBMIT_ABSTENTION_TOOL = 'quant_submit_research_abstention'
export const SUBMIT_SCHEDULED_REVIEW_TOOL = 'quant_submit_scheduled_review'
export const MAX_RESEARCH_FOLLOW_UP_OPTIONS = 7
export const MAX_RESEARCH_FOLLOW_UP_REASON = 180
export const MAX_VERIFIED_FOLLOW_UPS = 3
export const RESEARCH_PROPOSAL_MAX_AGE_MS = 5 * 60_000
export const RESEARCH_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/u

export type ResearchInstrument = { symbol: string; category: Category }
type ResearchFacts = Record<EvidenceKey, Record<string, unknown> | null> & {
  strategy:
    | (Record<string, unknown> & { scheduled_review?: ScheduledResearchReview & { freshness: 'current' | 'stale' } })
    | null
}
export type ResearchSnapshot = ResearchInstrument & {
  dataTimestamp: number
  referencePrice: number
  maximumExposure: number
  maximumLossFraction: number
  strategyIds: readonly string[]
  facts: ResearchFacts
  externalSentiment?: SentimentEvidence
  externalRepositories?: readonly RepositoryEvidence[]
}

export type ForecastErrorComparison = {
  samples: number
  model_mae_bps: string
  baseline_mae_bps: string
  relation: (typeof FORECAST_MAE_RELATIONS)[number]
}

export type AnalystReport = {
  role: ResearchRole
  stance: (typeof STANCES)[number]
  summary: string
  limitations: string[]
  evidence_refs: EvidenceKey[]
  scheduled_review_sha256?: string
  forecast_comparison?: ForecastErrorComparison
  research_follow_up?: ResearchFollowUp
  reviewed_follow_up?: VerifiedFollowUpCitation & { implication: string }
}

export type ResearchProposal = {
  instrument_id: string
  market_regime: (typeof REGIMES)[number]
  direction: (typeof DIRECTIONS)[number]
  strategy_id: string | null
  target_exposure: number
  confidence: number
  entry_conditions: string[]
  exit_conditions: string[]
  stop_loss: number | null
  take_profit: number | null
  risk_summary: string
  reasoning_summary: string
  expiry: number
  data_timestamp: number
}

const textSchema = (maxLength: number) => ({ type: 'string', minLength: 1, maxLength })
const conditionsSchema = { type: 'array', maxItems: 4, items: textSchema(180) }
const nullablePrice = { anyOf: [{ type: 'number', exclusiveMinimum: 0 }, { type: 'null' }] }
const analystFields = {
  stance: { type: 'string', enum: STANCES },
  summary: textSchema(500),
  limitations: conditionsSchema,
  evidence_refs: { type: 'array', maxItems: 5, uniqueItems: true, items: { type: 'string', enum: EVIDENCE_KEYS } },
}
const managerFields = {
  market_regime: { type: 'string', enum: REGIMES },
  direction: { type: 'string', enum: DIRECTIONS },
  strategy_id: { anyOf: [textSchema(96), { type: 'null' }] },
  target_exposure: { type: 'number', minimum: -1, maximum: 1 },
  confidence: { type: 'number', minimum: 0, maximum: 1 },
  entry_conditions: conditionsSchema,
  exit_conditions: conditionsSchema,
  stop_loss: nullablePrice,
  take_profit: nullablePrice,
  risk_summary: textSchema(500),
  reasoning_summary: textSchema(500),
}

export const REPORT_FIELDS = {
  type: 'object',
  additionalProperties: false,
  required: Object.keys(analystFields),
  properties: analystFields,
}
export const PROPOSAL_FIELDS = {
  type: 'object',
  additionalProperties: false,
  required: Object.keys(managerFields),
  properties: managerFields,
}

export const RESEARCH_SUBMISSION_PARAMETERS = {
  type: 'object',
  additionalProperties: false,
  required: ['ticket', 'report'],
  properties: {
    ticket: { type: 'string', pattern: RESEARCH_ID.source },
    report: { oneOf: [REPORT_FIELDS, PROPOSAL_FIELDS] },
  },
}

const scheduledAnalystFields = {
  ...analystFields,
  forecast_mae_relation: { type: 'string', enum: FORECAST_MAE_RELATIONS },
  follow_up_id: { type: 'integer', minimum: 1, maximum: MAX_RESEARCH_FOLLOW_UP_OPTIONS },
  follow_up_reason: textSchema(MAX_RESEARCH_FOLLOW_UP_REASON),
  verified_follow_up_id: {
    anyOf: [{ type: 'integer', minimum: 1, maximum: MAX_VERIFIED_FOLLOW_UPS }, { type: 'null' }],
  },
  verified_follow_up_outcome: { enum: ['met', 'not_met', null] },
  verified_follow_up_implication: { anyOf: [textSchema(MAX_RESEARCH_FOLLOW_UP_REASON), { type: 'null' }] },
}
const scheduledAnalystReport = {
  ...REPORT_FIELDS,
  required: Object.keys(scheduledAnalystFields),
  properties: scheduledAnalystFields,
}
export const SCHEDULED_REVIEW_PARAMETERS = {
  ...RESEARCH_SUBMISSION_PARAMETERS,
  properties: { ...RESEARCH_SUBMISSION_PARAMETERS.properties, report: scheduledAnalystReport },
}

const abstentionFields = {
  market_regime: managerFields.market_regime,
  confidence: managerFields.confidence,
  risk_summary: managerFields.risk_summary,
  reasoning_summary: managerFields.reasoning_summary,
}
export const RESEARCH_ABSTENTION_PARAMETERS = {
  ...RESEARCH_SUBMISSION_PARAMETERS,
  properties: {
    ...RESEARCH_SUBMISSION_PARAMETERS.properties,
    report: {
      type: 'object',
      additionalProperties: false,
      required: Object.keys(abstentionFields),
      properties: abstentionFields,
    },
  },
}

export function flatResearchReport(value: unknown) {
  const report = record(value)
  exactKeys(report, RESEARCH_ABSTENTION_PARAMETERS.properties.report.required)
  return {
    ...report,
    direction: 'flat',
    strategy_id: null,
    target_exposure: 0,
    entry_conditions: [],
    exit_conditions: [],
    stop_loss: null,
    take_profit: null,
  }
}

export function researchSubmissionTool(role: TeamRole, directionalReady: boolean, scheduled = false) {
  if (scheduled && role === 'strategy') return SUBMIT_SCHEDULED_REVIEW_TOOL
  return role === 'portfolio' && !directionalReady ? SUBMIT_ABSTENTION_TOOL : SUBMIT_RESEARCH_TOOL
}

export function readResearchSubmission(value: unknown) {
  const args = record(value)
  exactKeys(args, RESEARCH_SUBMISSION_PARAMETERS.required)
  if (typeof args.ticket !== 'string' || !RESEARCH_ID.test(args.ticket)) throw new Error('invalid_research_ticket')
  return { ticket: args.ticket, report: args.report }
}

export function record(value: unknown): Record<string, unknown> {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) throw new Error('invalid_research_arguments')
  return value as Record<string, unknown>
}

export function exactKeys(value: Record<string, unknown>, keys: string[]): void {
  if (Object.keys(value).length !== keys.length || keys.some((key) => !Object.hasOwn(value, key))) {
    throw new Error('invalid_research_arguments')
  }
}

/** Compare validated decimal strings without rounding trading or forecast metrics. */
export function compareResearchDecimals(left: string, right: string): -1 | 0 | 1 {
  function scaled(value: string): bigint {
    const [whole, fraction = ''] = value.split('.')
    return BigInt(`${whole}${fraction.padEnd(36, '0')}`)
  }
  const a = scaled(left)
  const b = scaled(right)
  return a === b ? 0 : a < b ? -1 : 1
}

function compareForecastError(model: unknown, baseline: unknown, samples: unknown): ForecastErrorComparison {
  if (
    typeof model !== 'string' ||
    !NONNEGATIVE_DECIMAL.test(model) ||
    typeof baseline !== 'string' ||
    !NONNEGATIVE_DECIMAL.test(baseline) ||
    typeof samples !== 'number' ||
    !Number.isSafeInteger(samples) ||
    samples <= 0
  )
    throw new Error('invalid_research_forecast')
  const comparison = compareResearchDecimals(model, baseline)
  return {
    samples,
    model_mae_bps: model,
    baseline_mae_bps: baseline,
    relation: comparison === 0 ? 'equal' : comparison < 0 ? 'lower' : 'higher',
  }
}

export function scheduledForecastError(review: Record<string, unknown>): ForecastErrorComparison {
  const forecast = record(review.forecast)
  const baseline = record(review.training_mean_baseline)
  if (forecast.samples !== baseline.samples) throw new Error('invalid_research_forecast')
  return compareForecastError(forecast.mae_bps, baseline.mae_bps, forecast.samples)
}

export function readForecastComparison(value: unknown): ForecastErrorComparison {
  const saved = record(value)
  const comparison = compareForecastError(saved.model_mae_bps, saved.baseline_mae_bps, saved.samples)
  if (saved.relation !== comparison.relation) throw new Error('invalid_research_forecast')
  return comparison
}

function choice<T extends string>(value: unknown, allowed: readonly T[]): T {
  const chosen = allowed.find((item) => value === item)
  if (chosen === undefined) throw new Error('invalid_research_arguments')
  return chosen
}

function finite(value: unknown, low: number, high: number): number {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < low || value > high) {
    throw new Error('invalid_research_arguments')
  }
  return value === 0 ? 0 : value
}

function statements(value: unknown): string[] {
  if (!Array.isArray(value) || value.length > 4) throw new Error('invalid_research_arguments')
  return value.map((item) => normalizeUntrustedText(item, 180))
}

export function validateAnalyst(role: ResearchRole, value: unknown, snapshot: ResearchSnapshot): AnalystReport {
  const report = record(value)
  exactKeys(report, REPORT_FIELDS.required)
  const stance = choice(report.stance, STANCES)
  const summary = normalizeUntrustedText(report.summary, 500)
  const limitations = statements(report.limitations)
  if (!Array.isArray(report.evidence_refs) || report.evidence_refs.length > EVIDENCE_KEYS.length) {
    throw new Error('invalid_research_arguments')
  }
  const refs = report.evidence_refs.map((ref) => choice(ref, EVIDENCE_KEYS))
  const primary = primaryResearchEvidence(role)
  if (
    new Set(refs).size !== refs.length ||
    refs.some((key) => snapshot.facts[key] === null) ||
    (stance === 'unavailable'
      ? limitations.length === 0
      : refs.length === 0 || (primary !== undefined && !refs.includes(primary)))
  ) {
    throw new Error('invalid_research_arguments')
  }
  return { role, stance, summary, limitations, evidence_refs: refs }
}

export function validateScheduledAnalyst(
  value: unknown,
  snapshot: ResearchSnapshot,
  evidenceSha256: string,
  comparison: ForecastErrorComparison,
  followUps: readonly ResearchFollowUpOption[],
  verifiedFollowUps: readonly VerifiedFollowUpEvidence[],
): AnalystReport {
  const {
    forecast_mae_relation,
    follow_up_id,
    follow_up_reason,
    verified_follow_up_id,
    verified_follow_up_outcome,
    verified_follow_up_implication,
    ...fields
  } = record(value)
  const report = validateAnalyst('strategy', fields, snapshot)
  if (forecast_mae_relation !== comparison.relation || !report.evidence_refs.includes('strategy'))
    throw new Error('scheduled_review_comparison_invalid')
  const followUp = followUps.find((option) => option.option_id === follow_up_id)
  if (followUp === undefined) throw new Error('scheduled_review_follow_up_invalid')
  const cited = verifiedFollowUps.find((_, index) => index + 1 === verified_follow_up_id)?.citation
  if (verifiedFollowUps.length === 0) {
    if (
      verified_follow_up_id !== null ||
      verified_follow_up_outcome !== null ||
      verified_follow_up_implication !== null
    )
      throw new Error('scheduled_review_verified_follow_up_invalid')
  } else if (cited === undefined || cited.outcome !== verified_follow_up_outcome) {
    throw new Error('scheduled_review_verified_follow_up_invalid')
  }
  return {
    ...report,
    scheduled_review_sha256: evidenceSha256,
    forecast_comparison: comparison,
    ...(cited === undefined
      ? {}
      : {
          reviewed_follow_up: {
            ...cited,
            implication: normalizeUntrustedText(verified_follow_up_implication, MAX_RESEARCH_FOLLOW_UP_REASON),
          },
        }),
    research_follow_up: {
      ...followUp,
      reason: normalizeUntrustedText(follow_up_reason, MAX_RESEARCH_FOLLOW_UP_REASON),
    },
  }
}

export function validateProposal(value: unknown, snapshot: ResearchSnapshot, now: number): ResearchProposal {
  const report = record(value)
  exactKeys(report, PROPOSAL_FIELDS.required)
  const direction = choice(report.direction, DIRECTIONS)
  const exposure = finite(report.target_exposure, -snapshot.maximumExposure, snapshot.maximumExposure)
  const confidence = finite(report.confidence, 0, 1)
  const entry = statements(report.entry_conditions)
  const exit = statements(report.exit_conditions)
  const strategy = report.strategy_id === null ? null : choice(report.strategy_id, snapshot.strategyIds)
  const stop = report.stop_loss === null ? null : finite(report.stop_loss, Number.MIN_VALUE, Number.MAX_VALUE)
  const take = report.take_profit === null ? null : finite(report.take_profit, Number.MIN_VALUE, Number.MAX_VALUE)
  const price = snapshot.referencePrice
  if (direction === 'flat') {
    if (exposure !== 0 || strategy !== null || stop !== null || take !== null) throw new Error('invalid_flat_proposal')
  } else {
    if (direction === 'short' && snapshot.category === 'spot') throw new Error('unsupported_research_direction')
    if (strategy === null || stop === null || take === null || entry.length === 0 || exit.length === 0) {
      throw new Error('incomplete_directional_proposal')
    }
    const ordered =
      direction === 'long' ? exposure > 0 && stop < price && take > price : exposure < 0 && take < price && stop > price
    const approximateDownside = (Math.abs(price - stop) / price) * Math.abs(exposure)
    if (!ordered || approximateDownside > snapshot.maximumLossFraction)
      throw new Error('proposal_exceeds_research_limits')
  }
  const expiry = snapshot.dataTimestamp + RESEARCH_PROPOSAL_MAX_AGE_MS
  if (now >= expiry) throw new Error('research_inputs_expired')
  return {
    instrument_id: `${snapshot.category}:${snapshot.symbol}`,
    market_regime: choice(report.market_regime, REGIMES),
    direction,
    strategy_id: strategy,
    target_exposure: exposure,
    confidence,
    entry_conditions: entry,
    exit_conditions: exit,
    stop_loss: stop,
    take_profit: take,
    risk_summary: normalizeUntrustedText(report.risk_summary, 500),
    reasoning_summary: normalizeUntrustedText(report.reasoning_summary, 500),
    expiry,
    data_timestamp: snapshot.dataTimestamp,
  }
}

export function assertResearchSnapshot(snapshot: ResearchSnapshot, request: ResearchInstrument, now: number): void {
  if (
    snapshot.symbol !== request.symbol ||
    snapshot.category !== request.category ||
    !Number.isSafeInteger(snapshot.dataTimestamp) ||
    snapshot.dataTimestamp > now ||
    now - snapshot.dataTimestamp >= RESEARCH_PROPOSAL_MAX_AGE_MS ||
    !Number.isFinite(snapshot.referencePrice) ||
    snapshot.referencePrice <= 0 ||
    !Number.isFinite(snapshot.maximumExposure) ||
    snapshot.maximumExposure <= 0 ||
    snapshot.maximumExposure > 1 ||
    !Number.isFinite(snapshot.maximumLossFraction) ||
    snapshot.maximumLossFraction <= 0 ||
    snapshot.maximumLossFraction > 1 ||
    Buffer.byteLength(JSON.stringify(snapshot)) > 32_768
  ) {
    throw new Error('research_snapshot_invalid')
  }
}
