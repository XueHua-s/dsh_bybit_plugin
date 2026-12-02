import { createHash } from 'node:crypto'
import {
  exactKeys,
  record,
  RESEARCH_ROLES,
  validateAnalyst,
  validateProposal,
  type AnalystReport,
  type ResearchProposal,
  type ResearchSnapshot,
} from './research-team-contract.js'
import { normalizeUntrustedText } from './trust.js'

export const SUBMIT_CHALLENGE_TOOL = 'quant_submit_research_challenge'
export const CHALLENGE_PROTOCOL = 'research-thesis-v1'
export const OBSERVATION_WINDOW_MS = 300_000
const SHA256 = /^[a-f0-9]{64}$/u
const horizons = [1, 4, 24] as const
export const challengeDigest = (value: unknown): string =>
  createHash('sha256').update(JSON.stringify(value)).digest('hex')
export type FrozenResearch = {
  version: typeof CHALLENGE_PROTOCOL
  frozen_at_ms: number
  proposal: ResearchProposal
  proposal_sha256: string
  evidence: { snapshot: ResearchSnapshot; analyst_reports: readonly AnalystReport[] }
  evidence_sha256: string
  evidence_ids: string[]
}
export type ThesisChallenge = {
  proposal_sha256: string
  evidence_sha256: string
  counter_case: string
  evidence_ids: string[]
  criterion: {
    metric: 'price_return_bps' | 'absolute_price_return_bps'
    comparator: 'lte' | 'gte'
    threshold_bps: number
    horizon_hours: 1 | 4 | 24
    due_at_ms: number
    observe_until_ms: number
  }
}
export type ChallengeObservation = {
  source_job_id: string
  snapshot_sha256: string
  observed_at_ms: number
  reference_price: number
  observed_price: number
  price_return_bps: number
  cash_return_bps: 0
  passive_long_gross_return_bps: number
  hypothetical_proposal_gross_return_bps: number
  actual_costs_bps: null
  actual_strategy_net_return_bps: null
}
export type ChallengeView = {
  frozen: Pick<FrozenResearch, 'version' | 'frozen_at_ms' | 'proposal_sha256' | 'evidence_sha256' | 'evidence_ids'>
  challenge: ThesisChallenge | null
  outcome: 'pending' | 'expired_unknown' | 'invalidated' | 'not_invalidated' | 'unavailable'
  observation?: ChallengeObservation
}
const reportKeys = ['proposal_sha256', 'evidence_sha256', 'counter_case', 'evidence_ids', 'criterion']
const criterionKeys = ['metric', 'comparator', 'threshold_bps', 'horizon_hours']

export function freezeResearch(
  snapshot: ResearchSnapshot,
  reports: readonly AnalystReport[],
  proposal: ResearchProposal,
  now: number,
): FrozenResearch {
  // Clone at the boundary so a caller cannot change the proposal/evidence during the independent turn.
  const evidence = JSON.parse(JSON.stringify({ snapshot, analyst_reports: reports })) as FrozenResearch['evidence']
  const evidence_ids = [
    ...Object.entries(evidence.snapshot.facts)
      .filter(([, value]) => value !== null)
      .map(([key, value]) => `${key}:${challengeDigest(value)}`),
    ...evidence.analyst_reports.map((report) => `${report.role}_report:${challengeDigest(report)}`),
    ...(snapshot.externalSentiment === undefined
      ? []
      : [`external_sentiment:${challengeDigest(evidence.snapshot.externalSentiment)}`]),
    ...(snapshot.externalRepositories === undefined
      ? []
      : [`external_repositories:${challengeDigest(evidence.snapshot.externalRepositories)}`]),
  ]
  return {
    version: CHALLENGE_PROTOCOL,
    frozen_at_ms: now,
    proposal: structuredClone(proposal),
    proposal_sha256: challengeDigest(proposal),
    evidence,
    evidence_sha256: challengeDigest(evidence),
    evidence_ids,
  }
}

export function readFrozenResearch(value: unknown): FrozenResearch {
  const saved = record(value)
  if (
    saved.version !== CHALLENGE_PROTOCOL ||
    typeof saved.frozen_at_ms !== 'number' ||
    !Number.isSafeInteger(saved.frozen_at_ms)
  )
    throw new Error('invalid_frozen_research')
  const evidence = record(saved.evidence)
  const raw = record(evidence.snapshot)
  if (
    typeof raw.referencePrice !== 'number' ||
    !Number.isFinite(raw.referencePrice) ||
    raw.referencePrice <= 0 ||
    typeof raw.dataTimestamp !== 'number' ||
    !Number.isSafeInteger(raw.dataTimestamp) ||
    typeof raw.symbol !== 'string' ||
    !/^[A-Z0-9]{1,24}USDT$/u.test(raw.symbol) ||
    !['linear', 'spot'].includes(String(raw.category)) ||
    !Array.isArray(raw.strategyIds) ||
    raw.strategyIds.length > 200 ||
    raw.strategyIds.some((id) => typeof id !== 'string' || !/^[A-Za-z0-9_.:-]{1,96}$/u.test(id))
  )
    throw new Error('invalid_frozen_research')
  for (const limit of ['maximumExposure', 'maximumLossFraction'])
    if (
      typeof raw[limit] !== 'number' ||
      !Number.isFinite(raw[limit]) ||
      (raw[limit] as number) <= 0 ||
      (raw[limit] as number) > 1
    )
      throw new Error('invalid_frozen_research')
  const facts = record(raw.facts)
  exactKeys(facts, ['market', 'technical', 'sentiment', 'strategy', 'risk'])
  for (const key of Object.keys(facts)) if (facts[key] !== null) record(facts[key])
  const snapshot = raw as ResearchSnapshot
  const proposal = record(saved.proposal)
  const { instrument_id, expiry, data_timestamp, ...fields } = proposal
  const checked = validateProposal(fields, snapshot, saved.frozen_at_ms)
  if (
    instrument_id !== checked.instrument_id ||
    expiry !== checked.expiry ||
    data_timestamp !== checked.data_timestamp ||
    snapshot.dataTimestamp > saved.frozen_at_ms ||
    snapshot.dataTimestamp < 0 ||
    !Array.isArray(evidence.analyst_reports)
  )
    throw new Error('invalid_frozen_research')
  const reports = evidence.analyst_reports.map((item) => {
    const { role, ...analystFields } = record(item)
    const selected = RESEARCH_ROLES.find((item) => item === role)
    if (selected === undefined) throw new Error('invalid_frozen_research')
    return validateAnalyst(selected, analystFields, snapshot)
  })
  if (
    reports.length !== RESEARCH_ROLES.length ||
    new Set(reports.map(({ role }) => role)).size !== RESEARCH_ROLES.length
  )
    throw new Error('invalid_frozen_research')
  const frozen = freezeResearch(snapshot, reports, proposal as ResearchProposal, saved.frozen_at_ms)
  if (
    saved.proposal_sha256 !== frozen.proposal_sha256 ||
    saved.evidence_sha256 !== frozen.evidence_sha256 ||
    JSON.stringify(saved.evidence_ids) !== JSON.stringify(frozen.evidence_ids)
  )
    throw new Error('invalid_frozen_research')
  return frozen
}

type ChallengeTarget = Pick<FrozenResearch, 'frozen_at_ms' | 'proposal_sha256' | 'evidence_sha256' | 'evidence_ids'> & {
  proposal: Pick<ResearchProposal, 'direction'>
}

export function validateChallenge(value: unknown, frozen: ChallengeTarget): ThesisChallenge {
  const input = record(value)
  exactKeys(input, reportKeys)
  if (
    input.proposal_sha256 !== frozen.proposal_sha256 ||
    input.evidence_sha256 !== frozen.evidence_sha256 ||
    !Array.isArray(input.evidence_ids) ||
    input.evidence_ids.length < 1 ||
    input.evidence_ids.length > 4 ||
    new Set(input.evidence_ids).size !== input.evidence_ids.length ||
    input.evidence_ids.some((id) => typeof id !== 'string' || !frozen.evidence_ids.includes(id))
  )
    throw new Error('invalid_research_challenge')
  const condition = record(input.criterion)
  exactKeys(condition, criterionKeys)
  const { metric, comparator, threshold_bps, horizon_hours } = condition
  const horizon = horizons.find((hours) => hours === horizon_hours)
  const direction = frozen.proposal.direction
  const expectedMetric = direction === 'flat' ? 'absolute_price_return_bps' : 'price_return_bps'
  const expectedComparator = direction === 'long' ? 'lte' : 'gte'
  if (
    metric !== expectedMetric ||
    comparator !== expectedComparator ||
    typeof threshold_bps !== 'number' ||
    !Number.isFinite(threshold_bps) ||
    Math.abs(threshold_bps) < 10 ||
    Math.abs(threshold_bps) > 5000 ||
    (direction === 'long' ? threshold_bps >= 0 : threshold_bps <= 0) ||
    horizon === undefined
  )
    throw new Error('invalid_research_challenge')
  const due_at_ms = frozen.frozen_at_ms + horizon * 3_600_000
  return {
    proposal_sha256: frozen.proposal_sha256,
    evidence_sha256: frozen.evidence_sha256,
    counter_case: normalizeUntrustedText(input.counter_case, 500),
    evidence_ids: [...input.evidence_ids] as string[],
    criterion: {
      metric: expectedMetric,
      comparator: expectedComparator,
      threshold_bps,
      horizon_hours: horizon,
      due_at_ms,
      observe_until_ms: due_at_ms + OBSERVATION_WINDOW_MS,
    },
  }
}

export function readChallenge(value: unknown, frozen: ChallengeTarget): ThesisChallenge {
  const input = record(value)
  const { due_at_ms, observe_until_ms, ...criterion } = record(input.criterion)
  const checked = validateChallenge({ ...input, criterion }, frozen)
  if (due_at_ms !== checked.criterion.due_at_ms || observe_until_ms !== checked.criterion.observe_until_ms)
    throw new Error('invalid_research_challenge')
  return checked
}

export function challengeOutcome(
  challenge: ThesisChallenge,
  priceReturnBps: number,
): 'invalidated' | 'not_invalidated' {
  const { metric, comparator, threshold_bps } = challenge.criterion
  const observed = metric === 'absolute_price_return_bps' ? Math.abs(priceReturnBps) : priceReturnBps
  return (comparator === 'lte' ? observed <= threshold_bps : observed >= threshold_bps)
    ? 'invalidated'
    : 'not_invalidated'
}

/** Validate the bounded display boundary as well as the immutable internal records. */
export function projectChallengeView(value: unknown): ChallengeView {
  const view = record(value)
  const frozen = record(view.frozen)
  if (
    frozen.version !== CHALLENGE_PROTOCOL ||
    typeof frozen.frozen_at_ms !== 'number' ||
    !Number.isSafeInteger(frozen.frozen_at_ms) ||
    frozen.frozen_at_ms < 0 ||
    typeof frozen.proposal_sha256 !== 'string' ||
    !SHA256.test(frozen.proposal_sha256) ||
    typeof frozen.evidence_sha256 !== 'string' ||
    !SHA256.test(frozen.evidence_sha256) ||
    !Array.isArray(frozen.evidence_ids) ||
    frozen.evidence_ids.length > 16 ||
    frozen.evidence_ids.some((id) => typeof id !== 'string' || !/^[a-z_]{1,30}:[a-f0-9]{64}$/u.test(id))
  )
    throw new Error('invalid_challenge_view')
  const base = {
    frozen: {
      version: CHALLENGE_PROTOCOL,
      frozen_at_ms: frozen.frozen_at_ms,
      proposal_sha256: frozen.proposal_sha256,
      evidence_sha256: frozen.evidence_sha256,
      evidence_ids: frozen.evidence_ids as string[],
    },
  } as const
  if (view.challenge === null && view.outcome === 'unavailable')
    return { ...base, challenge: null, outcome: 'unavailable' }
  const input = record(view.challenge)
  const criterion = record(input.criterion)
  const direction =
    criterion.metric === 'absolute_price_return_bps' ? 'flat' : criterion.comparator === 'lte' ? 'long' : 'short'
  const checked = readChallenge(input, { ...base.frozen, proposal: { direction } })
  const outcome = ['pending', 'expired_unknown', 'invalidated', 'not_invalidated', 'unavailable'].find(
    (item) => item === view.outcome,
  ) as ChallengeView['outcome'] | undefined
  if (outcome === undefined) throw new Error('invalid_challenge_view')
  if (view.observation === undefined) {
    if (outcome === 'invalidated' || outcome === 'not_invalidated') throw new Error('invalid_challenge_view')
    return { ...base, challenge: checked, outcome }
  }
  const observed = record(view.observation)
  const numeric = [
    'observed_at_ms',
    'reference_price',
    'observed_price',
    'price_return_bps',
    'cash_return_bps',
    'passive_long_gross_return_bps',
    'hypothetical_proposal_gross_return_bps',
  ]
  if (
    typeof observed.source_job_id !== 'string' ||
    !/^[a-f0-9-]{36}$/u.test(observed.source_job_id) ||
    typeof observed.snapshot_sha256 !== 'string' ||
    !SHA256.test(observed.snapshot_sha256) ||
    numeric.some((key) => typeof observed[key] !== 'number' || !Number.isFinite(observed[key])) ||
    observed.actual_costs_bps !== null ||
    observed.actual_strategy_net_return_bps !== null ||
    observed.cash_return_bps !== 0 ||
    (observed.reference_price as number) <= 0 ||
    (observed.observed_price as number) <= 0 ||
    (observed.observed_at_ms as number) < checked.criterion.due_at_ms ||
    (observed.observed_at_ms as number) > checked.criterion.observe_until_ms ||
    challengeOutcome(checked, observed.price_return_bps as number) !== outcome
  )
    throw new Error('invalid_challenge_view')
  return { ...base, challenge: checked, outcome, observation: observed as ChallengeObservation }
}
