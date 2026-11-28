import {
  PROPOSAL_FIELDS,
  REPORT_FIELDS,
  RESEARCH_ID,
  RESEARCH_ROLES,
  record,
  type AnalystReport,
} from './lib/research-team-contract.js'
import { normalizeUntrustedText } from './lib/trust.js'
import {
  RESEARCH_PANEL_PATH,
  type ResearchPanelJob,
  type ResearchPanelProposal,
  type ResearchPanelResponse,
} from './research-panel-contract.js'
import type { HostRuntime } from './host-runtime.js'

const roles = [...RESEARCH_ROLES, 'portfolio'] as const
const reasons = [
  'source_unavailable',
  'analyst_evidence_incomplete',
  'portfolio_proposal_unavailable',
  'research_cleanup_unconfirmed',
  'research_deadline_elapsed',
  'research_interrupted',
  'research_record_not_persisted',
]
const reportFields = REPORT_FIELDS.properties
const proposalFields = PROPOSAL_FIELDS.properties

export function registerResearchPanel({ ctx, settings, researchTeam }: HostRuntime): void {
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

function projectReport(value: unknown): AnalystReport {
  const report = record(value)
  return {
    role: oneOf(report.role, RESEARCH_ROLES),
    stance: oneOf(report.stance, reportFields.stance.enum),
    summary: normalizeUntrustedText(report.summary, reportFields.summary.maxLength),
    limitations: list(report.limitations, reportFields.limitations.maxItems, (item) =>
      normalizeUntrustedText(item, reportFields.limitations.items.maxLength),
    ),
    evidence_refs: list(report.evidence_refs, reportFields.evidence_refs.maxItems, (item) =>
      oneOf(item, reportFields.evidence_refs.items.enum),
    ),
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

function projectJob(status: Record<string, unknown>): ResearchPanelJob {
  const state = oneOf(status.state, ['running', 'completed', 'failed', 'unsealed'])
  if (typeof status.jobId !== 'string' || !RESEARCH_ID.test(status.jobId)) throw new Error('invalid_research_record')
  const request = status.request === undefined ? null : record(status.request)
  const selection = status.model === undefined ? null : record(status.model)
  const reports = list(status.reports ?? [], RESEARCH_ROLES.length, projectReport)
  const proposal = state === 'completed' ? projectProposal(status.proposal) : null
  const active = list(status.runningRoles ?? [], roles.length, (role) => oneOf(role, roles))
  return {
    state,
    jobId: status.jobId,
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
    roles: roles.map((role) => {
      const report = reports.find((item) => item.role === role) ?? null
      const phase =
        report !== null || (role === 'portfolio' && proposal !== null)
          ? 'complete'
          : active.includes(role)
            ? 'running'
            : state === 'running'
              ? 'pending'
              : 'missing'
      return { role, report, phase }
    }),
    proposal,
  }
}
