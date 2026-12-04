import { validateDshApiValue } from '@bybit-quant/quant-api-client'
import type { DshAgentStatus } from '@bybit-quant/quant-api-client'
import { projectJob } from './host-research-panel.js'
import type { HostRuntime } from './host-runtime.js'
import { dashboardOriginAllowed } from './lib/dashboard-origin.js'
import { RESEARCH_ID } from './lib/research-team-contract.js'
import { evidenceEnvelope } from './lib/trust.js'

const decisionId = /^[A-Za-z0-9_.:-]{1,128}$/u
const decisionKeys = new Set(['source', 'limit', 'before', 'job_id'])

function reply(body: object, status = 200): Response {
  return Response.json(body, { status, headers: { 'cache-control': 'no-store' } })
}

function agents({ settings, aiScheduler, researchTeam }: HostRuntime): Response {
  const loop = aiScheduler.snapshot()
  const research = researchTeam.runtimeStatus()
  const researchState = !settings.aiEnabled
    ? 'disabled'
    : settings.env !== 'testnet'
      ? 'environment_rejected'
      : research.state
  const current = researchState === 'running' ? projectJob(researchTeam.panelStatus(undefined)) : null
  const value: DshAgentStatus = {
    environment: settings.env,
    background: {
      state: loop.state,
      enabled: loop.enabled,
      environment: loop.environment,
      interval_ms: loop.intervalMs,
      next_run_at_ms: loop.nextRunAt,
      last_started_at_ms: loop.lastStartedAt,
      last_completed_at_ms: loop.lastCompletedAt,
      consecutive_failures: loop.consecutiveFailures,
      pending_recovery: loop.pendingRecovery?.length ?? 0,
      last_outcome: loop.lastRun?.outcome ?? null,
      decisions_recorded: loop.lastRun?.decisionsRecorded ?? null,
    },
    research: {
      state: researchState,
      active_job_id: current?.jobId ?? null,
      running_roles: current?.roles.filter((entry) => entry.phase === 'running').map((entry) => entry.role) ?? [],
      last_outcome: research.lastOutcome,
    },
  }
  return validateDshApiValue('DshAgentStatus', value) ? reply(value) : reply({ code: 'unavailable' }, 503)
}

function simulation({ settings, store }: HostRuntime, limit: number, before: string | null): Response {
  const rows = store.get().ai?.decisions ?? []
  const end = before === null ? rows.length : rows.findIndex((row) => row.id === before)
  if (end < 0) return reply({ code: 'not_found' }, 404)
  if (before !== null && rows.findLastIndex((row) => row.id === before) !== end) {
    return reply({ code: 'request_conflict' }, 409)
  }
  const start = Math.max(0, end - limit)
  const items = rows
    .slice(start, end)
    .reverse()
    .map((row) => ({
      id: row.id,
      symbol: row.symbol,
      recorded_at_ms: row.time,
      direction: row.action,
      status: row.status,
      confidence: row.confidence,
      risk_allowed: row.gate?.allowed ?? null,
      trusted: false as const,
      thesis: evidenceEnvelope(row.thesis, 'agent').text.slice(0, 500),
      invalidation: evidenceEnvelope(row.invalidation, 'agent').text.slice(0, 500),
    }))
  const data = {
    source: 'local_simulation',
    environment: settings.env,
    items,
    next_before: start === 0 ? null : (items.at(-1)?.id ?? null),
  }
  return validateDshApiValue('DshDecisionResponse', data) ? reply(data) : reply({ code: 'unavailable' }, 503)
}

function researchDecision({ settings, researchTeam }: HostRuntime, jobId: string | null): Response {
  if (settings.env !== 'testnet') return reply({ code: 'forbidden' }, 403)
  const observed = researchTeam.panelStatus(jobId ?? undefined)
  if (observed.ok !== true) {
    return observed.code === 'research_job_not_found'
      ? reply({ code: 'not_found' }, 404)
      : reply({ code: 'unavailable' }, 503)
  }
  const job = observed.state === 'empty' ? null : projectJob(observed)
  const proposal = job?.state === 'completed' ? job.proposal : null
  const instrument = job?.instrument
  if (jobId !== null && (proposal == null || instrument == null)) return reply({ code: 'not_ready' }, 409)
  const decision =
    job && proposal && instrument
      ? {
          id: job.jobId,
          symbol: instrument.symbol,
          category: instrument.category,
          direction: proposal.direction,
          strategy_id: proposal.strategy_id,
          target_exposure: proposal.target_exposure,
          confidence: proposal.confidence,
          data_at_ms: proposal.data_timestamp,
          expires_at_ms: proposal.expiry,
          trusted: false,
          reasoning_summary: proposal.reasoning_summary,
          risk_summary: proposal.risk_summary,
        }
      : null
  const data = { source: 'research_team', environment: 'testnet', decision }
  return validateDshApiValue('DshDecisionResponse', data) ? reply(data) : reply({ code: 'unavailable' }, 503)
}

function decisions(runtime: HostRuntime, query: URLSearchParams): Response {
  const deduplicated = new Set(query.keys())
  if (deduplicated.size !== query.size || [...deduplicated].some((key) => !decisionKeys.has(key))) {
    return reply({ code: 'invalid_arguments' }, 422)
  }
  const source = query.get('source') ?? 'local_simulation'
  const before = query.get('before')
  const limit = query.get('limit')
  const job = query.get('job_id')
  if (source === 'local_simulation' && job === null && (before === null || decisionId.test(before))) {
    const size = limit === null ? 20 : /^[0-9]{1,2}$/u.test(limit) ? Number(limit) : 0
    if (size >= 1 && size <= 25) return simulation(runtime, size, before)
  }
  if (source === 'research_team' && before === null && limit === null && (job === null || RESEARCH_ID.test(job)))
    return researchDecision(runtime, job)
  return reply({ code: 'invalid_arguments' }, 422)
}

export function registerAgentApi(runtime: HostRuntime): void {
  runtime.ctx.inject(['webServer', 'connection'], (web) => {
    for (const path of ['/api/v1/agents/status', '/api/v1/decisions'] as const) {
      web.effect(
        () =>
          web.connection.fetch.register({
            path,
            methods: ['GET'],
            requestBody: 'buffered',
            fetch(request) {
              const url = new URL(request.url)
              if (!dashboardOriginAllowed(request, url)) return reply({ code: 'forbidden' }, 403)
              if (request.method !== 'GET') return new Response(null, { status: 405, headers: { allow: 'GET' } })
              try {
                if (path === '/api/v1/decisions') return decisions(runtime, url.searchParams)
                return url.search === '' ? agents(runtime) : reply({ code: 'invalid_arguments' }, 422)
              } catch {
                return reply({ code: 'unavailable' }, 503)
              }
            },
          }),
        'bybit-quant: authenticated Agent API',
      )
    }
  })
}
