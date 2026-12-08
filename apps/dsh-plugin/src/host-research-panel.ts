import { projectChallengeView } from './lib/research-thesis-challenge.js'
import {
  MAX_VERIFIED_FOLLOW_UPS,
  MAX_RESEARCH_FOLLOW_UP_REASON,
  PROPOSAL_FIELDS,
  REPORT_FIELDS,
  RESEARCH_ID,
  RESEARCH_ROLES,
  readForecastComparison,
  record,
  type AnalystReport,
} from './lib/research-team-contract.js'
import { readVerifiedFollowUpCitation, type VerifiedFollowUpCitation } from './lib/research-follow-up-evidence.js'
import { normalizeUntrustedText } from './lib/trust.js'
import { projectResearchRoleActivity, type ResearchRoleActivityView } from './lib/research-role-activity.js'
import { readResearchFollowUp } from './lib/research-follow-up.js'
import { readFollowUpResult, type ResearchFollowUpResultView } from './lib/research-follow-up-result.js'
import {
  RESEARCH_PANEL_PATH,
  type ResearchPanelJob,
  type ResearchPanelProposal,
  type ResearchPanelResponse,
} from './research-panel-contract.js'
import type { HostRuntime } from './host-runtime.js'
import { registerRepositoryPanel } from './host-repository-panel.js'

const roles = [...RESEARCH_ROLES, 'portfolio'] as const
const reasons = [
  'source_unavailable',
  'analyst_evidence_incomplete',
  'portfolio_proposal_unavailable',
  'independent_challenge_unavailable',
  'research_cleanup_unconfirmed',
  'research_deadline_elapsed',
  'research_interrupted',
  'research_record_not_persisted',
]
const reportFields = REPORT_FIELDS.properties
const proposalFields = PROPOSAL_FIELDS.properties
const digest = /^[a-f0-9]{64}$/u

export function registerResearchPanel(runtime: HostRuntime): void {
  registerRepositoryPanel(runtime)
  const { ctx, settings, researchTeam } = runtime
  ctx.inject(['webServer', 'connection'], (web) => {
    web.effect(
      () =>
        web.connection.fetch.register({
          path: RESEARCH_PANEL_PATH,
          methods: ['GET'],
          requestBody: 'buffered',
          fetch(request) {
            if (settings.env !== 'testnet') return respond({ ok: false, code: 'disabled' }, 403)
            const query = new URL(request.url).searchParams
            const id = query.get('job') ?? undefined
            if (
              [...query.keys()].some((key) => key !== 'job') ||
              query.getAll('job').length > 1 ||
              (id !== undefined && !RESEARCH_ID.test(id))
            )
              return respond({ ok: false, code: 'invalid_job' }, 422)
            const status = researchTeam.panelStatus(id)
            if (status.ok !== true)
              return status.code === 'research_job_not_found' && id !== undefined
                ? respond({ ok: false, code: 'job_not_found' }, 404)
                : respond({ ok: false, code: 'unavailable' }, 503)
            try {
              const job = status.state === 'empty' ? null : projectJob(status)
              return respond({ ok: true, environment: 'testnet', job })
            } catch {
              return respond({ ok: false, code: 'unavailable' }, 503)
            }
          },
        }),
      'bybit-quant: research team dashboard',
    )
  })
}

function respond(data: ResearchPanelResponse, status = 200): Response {
  return Response.json(data, { status, headers: { 'cache-control': 'no-store' } })
}

function timestamp(value: unknown): number {
  if (typeof value !== 'number' || !Number.isSafeInteger(value) || value < 0 || value > 8.64e15)
    throw new Error('invalid_research_record')
  return value
}

function fraction(value: unknown, minimum: number): number {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < minimum || value > 1)
    throw new Error('invalid_research_record')
  return value
}

function list<T>(value: unknown, cap: number, read: (item: unknown) => T): T[] {
  if (!Array.isArray(value) || value.length > cap) throw new Error('invalid_research_record')
  return value.map(read)
}

function oneOf<const T extends string>(value: unknown, choices: readonly T[]): T {
  const selected = choices.find((choice) => choice === value)
  if (selected === undefined) throw new Error('invalid_research_record')
  return selected
}

function projectReport(
  value: unknown,
  trigger: ResearchPanelJob['trigger'],
  verified: readonly VerifiedFollowUpCitation[],
): AnalystReport {
  const report = record(value)
  const role = oneOf(report.role, RESEARCH_ROLES)
  const comparison = report.forecast_comparison
  const followUp = report.research_follow_up
  const cited =
    report.reviewed_follow_up === undefined ? undefined : readVerifiedFollowUpCitation(report.reviewed_follow_up)
  if (
    comparison !== undefined &&
    (role !== 'strategy' || trigger === undefined || report.scheduled_review_sha256 !== trigger.evidenceSha256)
  )
    throw new Error('invalid_research_record')
  if (followUp !== undefined && (comparison === undefined || trigger === undefined))
    throw new Error('invalid_research_record')
  if (
    cited !== undefined &&
    (role !== 'strategy' ||
      comparison === undefined ||
      !verified.some(
        (reference) =>
          reference.source_job_id === cited.source_job_id &&
          reference.result_record_sha256 === cited.result_record_sha256 &&
          reference.observed_evidence_sha256 === cited.observed_evidence_sha256 &&
          reference.outcome === cited.outcome,
      ))
  )
    throw new Error('invalid_research_record')
  return {
    role,
    stance: oneOf(report.stance, reportFields.stance.enum),
    summary: normalizeUntrustedText(report.summary, reportFields.summary.maxLength),
    limitations: list(report.limitations, reportFields.limitations.maxItems, (item) =>
      normalizeUntrustedText(item, reportFields.limitations.items.maxLength),
    ),
    evidence_refs: list(report.evidence_refs, reportFields.evidence_refs.maxItems, (item) =>
      oneOf(item, reportFields.evidence_refs.items.enum),
    ),
    ...(comparison === undefined ? {} : { forecast_comparison: readForecastComparison(comparison) }),
    ...(cited === undefined
      ? {}
      : {
          reviewed_follow_up: {
            ...cited,
            implication: normalizeUntrustedText(
              record(report.reviewed_follow_up).implication,
              MAX_RESEARCH_FOLLOW_UP_REASON,
            ),
          },
        }),
    ...(followUp === undefined || trigger === undefined
      ? {}
      : { research_follow_up: readResearchFollowUp(followUp, trigger.windowEndMs) }),
  }
}

function projectProposal(value: unknown): ResearchPanelProposal {
  const proposal = record(value)
  return {
    direction: oneOf(proposal.direction, proposalFields.direction.enum),
    strategy_id: proposal.strategy_id === null ? null : normalizeUntrustedText(proposal.strategy_id, 96),
    target_exposure: fraction(proposal.target_exposure, -1),
    confidence: fraction(proposal.confidence, 0),
    reasoning_summary: normalizeUntrustedText(proposal.reasoning_summary, proposalFields.reasoning_summary.maxLength),
    risk_summary: normalizeUntrustedText(proposal.risk_summary, proposalFields.risk_summary.maxLength),
    expiry: timestamp(proposal.expiry),
    data_timestamp: timestamp(proposal.data_timestamp),
  }
}

function projectTrigger(value: unknown): NonNullable<ResearchPanelJob['trigger']> {
  const { scheduleSha256, evidenceSha256, windowEndMs } = record(value)
  if (
    typeof scheduleSha256 !== 'string' ||
    !digest.test(scheduleSha256) ||
    typeof evidenceSha256 !== 'string' ||
    !digest.test(evidenceSha256)
  )
    throw new Error('invalid_research_record')
  return { scheduleSha256, evidenceSha256, windowEndMs: timestamp(windowEndMs) }
}

export function projectJob(status: Record<string, unknown>): ResearchPanelJob {
  const state = oneOf(status.state, ['running', 'completed', 'failed', 'unsealed'])
  if (typeof status.jobId !== 'string' || !RESEARCH_ID.test(status.jobId)) throw new Error('invalid_research_record')
  const request = status.request === undefined ? null : record(status.request)
  const selection = status.model === undefined ? null : record(status.model)
  const trigger = status.trigger === undefined ? undefined : projectTrigger(status.trigger)
  const verified = list(status.verified_follow_ups ?? [], MAX_VERIFIED_FOLLOW_UPS, (value) =>
    readVerifiedFollowUpCitation(record(value).citation),
  )
  const reports = list(status.reports ?? [], RESEARCH_ROLES.length, (value) => projectReport(value, trigger, verified))
  const followUp = reports.find(({ role }) => role === 'strategy')?.research_follow_up
  let followUpResult: ResearchFollowUpResultView | undefined
  if (followUp !== undefined && status.follow_up_result !== undefined) {
    const source = record(status.follow_up_result)
    followUpResult =
      source.outcome === 'unavailable' ? { outcome: 'unavailable' } : readFollowUpResult(source, followUp)
  }
  // A frozen portfolio receipt survives failed/interrupted review; it is never a terminal decision.
  const proposal = state === 'completed' && status.proposal != null ? projectProposal(status.proposal) : null
  const provisional =
    state !== 'completed' && status.frozen_research !== undefined
      ? projectProposal(record(status.frozen_research).proposal)
      : null
  const active = list(status.runningRoles ?? [], roles.length, (role) => oneOf(role, roles))
  const thesisReview = status.thesis_review === undefined ? undefined : projectChallengeView(status.thesis_review)
  const published = new Set<ResearchRoleActivityView['role']>(reports.map((report) => report.role))
  if (proposal !== null || provisional !== null) published.add('portfolio')
  if (thesisReview?.challenge != null) published.add('challenge')
  const activities = projectResearchRoleActivity(status.role_activity, state, published)
  return {
    state,
    jobId: status.jobId,
    ...(trigger === undefined ? {} : { trigger }),
    ...(thesisReview === undefined ? {} : { thesis_review: thesisReview }),
    ...(followUpResult === undefined ? {} : { follow_up_result: followUpResult }),
    startedAt: status.startedAt === undefined ? null : timestamp(status.startedAt),
    instrument:
      request === null
        ? null
        : {
            category: oneOf(request.category, ['linear', 'spot']),
            symbol: normalizeUntrustedText(request.symbol, 32),
          },
    model:
      selection === null
        ? null
        : {
            provider: normalizeUntrustedText(selection.provider, 96),
            model: normalizeUntrustedText(selection.model, 160),
          },
    reason: reasons.find((code) => code === status.reason) ?? null,
    challenge_activity: activities?.find((item) => item.role === 'challenge') ?? null,
    roles: roles.map((role) => {
      const report = reports.find((item) => item.role === role) ?? null
      const activity = activities?.find((item) => item.role === role) ?? null
      const phase =
        report !== null || (role === 'portfolio' && (proposal !== null || provisional !== null))
          ? 'complete'
          : activity !== null
            ? activity.phase
            : state === 'running'
              ? active.includes(role)
                ? 'running'
                : 'pending'
              : 'unknown'
      return { role, report, phase, activity }
    }),
    proposal,
    provisional_proposal: provisional,
  }
}
