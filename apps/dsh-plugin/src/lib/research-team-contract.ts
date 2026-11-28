import { normalizeUntrustedText } from './trust.js'
import type { Category } from './bybit-types.js'
import type { SentimentEvidence } from './sentiment-evidence.js'
import type { RepositoryEvidence } from './repository-evidence.js'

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

export const SUBMIT_RESEARCH_TOOL = 'quant_submit_research_report'
export const SUBMIT_ABSTENTION_TOOL = 'quant_submit_research_abstention'
export const RESEARCH_PROPOSAL_MAX_AGE_MS = 5 * 60_000
export const RESEARCH_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/u

export type ResearchInstrument = { symbol: string; category: Category }
export type ResearchSnapshot = ResearchInstrument & {
  dataTimestamp: number
  referencePrice: number
  maximumExposure: number
  maximumLossFraction: number
  strategyIds: readonly string[]
  facts: Record<EvidenceKey, Record<string, unknown> | null>
  externalSentiment?: SentimentEvidence
  externalRepositories?: readonly RepositoryEvidence[]
}

export type AnalystReport = {
  role: ResearchRole
  stance: (typeof STANCES)[number]
  summary: string
  limitations: string[]
  evidence_refs: EvidenceKey[]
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

export function researchSubmissionTool(role: TeamRole, directionalReady: boolean) {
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
