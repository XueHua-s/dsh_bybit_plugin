import { checkedResearchJobRead } from './research-output-check.js'
import { challengePromptEvidence, validateChallengeForm } from './research-challenge-form.js'
import { freezeResearch, type FrozenResearch, type ThesisChallenge } from './research-thesis-challenge.js'
import { createResearchChallengeTracker } from './research-challenge-tracker.js'
import { RESEARCH_CHALLENGE_PROMPT_VERSION } from '../prompts/bybit-quant/research-challenge-v3.js'
import { createHash, randomUUID } from 'node:crypto'
import { RESEARCH_TEAM_PROMPT_VERSION } from '../prompts/bybit-quant/research-team-v4.js'
import { SCHEDULED_RESEARCH_PROMPT_VERSION } from '../prompts/bybit-quant/research-team-scheduled-v6.js'
import { isAgentServices, safeSelection, type AgentServices, type ModelSelection } from './ai-agent-services.js'
import { abortable, runResearchTurn } from './research-team-agent.js'
import { createResearchStore } from './research-team-store.js'
import { createResearchRoleActivity, type ResearchRoleRecorder } from './research-role-activity.js'
import { scheduledFollowUpOptions, type ResearchFollowUpOption } from './research-follow-up.js'
import { createResearchFollowUpTracker } from './research-follow-up-tracker.js'
import type { VerifiedFollowUpEvidence } from './research-follow-up-evidence.js'
import {
  RESEARCH_ROLES,
  availableResearchEvidence,
  assertResearchSnapshot,
  flatResearchReport,
  scheduledForecastError,
  validateAnalyst,
  validateProposal,
  validateScheduledAnalyst,
  type AnalystReport,
  type ForecastErrorComparison,
  type ResearchInstrument,
  type ResearchProposal,
  type ResearchSnapshot,
  type TeamRole,
} from './research-team-contract.js'

const TEAM_DEADLINE_MS = 180_000
const ANALYST_BATCH = 3
const REQUIRED_DIRECTIONAL_ROLES = new Set(['market', 'technical', 'strategy', 'risk'])

function supportsDirectionalReport(snapshot: ResearchSnapshot, reports: readonly AnalystReport[]): boolean {
  return (
    snapshot.strategyIds.length > 0 &&
    !reports.some((report) => report.stance === 'unavailable' && REQUIRED_DIRECTIONAL_ROLES.has(report.role))
  )
}

type Receipt = AnalystReport | ResearchProposal | ThesisChallenge
export type ScheduledResearchTrigger = { scheduleSha256: string; evidenceSha256: string; windowEndMs: number }
type ScheduledReview = {
  evidenceSha256: string
  forecastComparison: ForecastErrorComparison
  followUps: readonly ResearchFollowUpOption[]
  verifiedFollowUps: readonly VerifiedFollowUpEvidence[]
}
type Ticket = {
  role: TeamRole | 'challenge'
  snapshot: ResearchSnapshot
  signal: AbortSignal
  reports: readonly AnalystReport[]
  review?: ScheduledReview
  complete(): void
  frozen?: FrozenResearch
  receipt?: Receipt
  activity?: ResearchRoleRecorder
}
type ResearchJob = {
  id: string
  request: ResearchInstrument
  selection: ModelSelection
  startedAt: number
  controller: AbortController
  reports: AnalystReport[]
  activity?: ReturnType<typeof createResearchRoleActivity>
  trigger?: ScheduledResearchTrigger
  verifiedFollowUps: readonly VerifiedFollowUpEvidence[]
}

export type ResearchRuntimeStatus = {
  state: 'not_configured' | 'idle' | 'running' | 'blocked' | 'stopping'
  runningRoles: number
  lastOutcome: 'completed' | 'failed' | 'unsealed' | null
}

function scheduledJobId(trigger: ScheduledResearchTrigger): string {
  const hex = createHash('sha256').update(`research:${trigger.scheduleSha256}:${trigger.evidenceSha256}`).digest('hex')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-4${hex.slice(13, 16)}-8${hex.slice(17, 20)}-${hex.slice(20, 32)}`
}

export function createResearchTeam(options: { directory: string; deadlineMs?: number; now?: () => number }) {
  const clock = options.now ?? Date.now
  const store = createResearchStore(options.directory)
  const followUps = createResearchFollowUpTracker(store)
  const challenges = createResearchChallengeTracker(store)
  const tickets = new Map<string, Ticket>()
  let services: AgentServices | undefined
  let active: ResearchJob | undefined
  let lastStarted: string | undefined
  let work: Promise<void> | undefined
  let storageFailure: Record<string, unknown> | undefined
  let disposed = false
  let cleanupUncertain = false
  let lastOutcome: ResearchRuntimeStatus['lastOutcome'] = null

  function configure(value: unknown): void {
    if (isAgentServices(value)) services = value
  }

  function markUncertain(): void {
    cleanupUncertain = true
  }

  async function collectRole(
    role: TeamRole | 'challenge',
    snapshot: ResearchSnapshot,
    signal: AbortSignal,
    selection: ModelSelection,
    runtime: AgentServices,
    reports: readonly AnalystReport[],
    scheduled?: ScheduledReview,
    frozen?: FrozenResearch,
  ): Promise<Receipt> {
    const activity = active?.activity?.role(role)
    const ticket = randomUUID()
    let complete!: () => void
    const accepted = new Promise<void>((resolve) => {
      complete = resolve
    })
    const review = role === 'strategy' ? scheduled : undefined
    const slot: Ticket = {
      role,
      snapshot,
      signal,
      reports,
      complete,
      ...(activity === undefined ? {} : { activity }),
      ...(frozen === undefined ? {} : { frozen }),
      ...(review === undefined ? {} : { review }),
    }
    tickets.set(ticket, slot)
    try {
      const { externalSentiment, externalRepositories, ...sharedSnapshot } = snapshot
      await runResearchTurn({
        role,
        selection,
        ticket,
        services: runtime,
        signal,
        markUncertain,
        available: availableResearchEvidence(snapshot),
        directionalReady: supportsDirectionalReport(snapshot, reports),
        scheduled: scheduled !== undefined,
        accepted,
        ...(activity === undefined ? {} : { observeTurn: activity.turn }),
        facts: JSON.stringify(
          role === 'challenge'
            ? frozen === undefined
              ? {}
              : challengePromptEvidence(frozen)
            : {
                ...(scheduled === undefined ? {} : { timestamp_format: 'UTC Unix epoch milliseconds' }),
                ...(review === undefined
                  ? {}
                  : {
                      forecast_comparison: review.forecastComparison,
                      follow_up_options: review.followUps,
                      verified_follow_ups: review.verifiedFollowUps.map((item, index) => ({ id: index + 1, ...item })),
                    }),
                snapshot: {
                  ...sharedSnapshot,
                  ...(role === 'sentiment' ? { externalSentiment } : {}),
                  ...(role === 'strategy' ? { externalRepositories } : {}),
                },
                ...(role === 'portfolio' ? { analyst_reports: reports } : {}),
              },
        ),
      })
      if (signal.aborted || slot.receipt === undefined) throw new Error('research_report_missing')
      return slot.receipt
    } finally {
      activity?.finish()
      tickets.delete(ticket)
    }
  }

  async function execute(
    job: ResearchJob,
    runtime: AgentServices,
    selection: ModelSelection,
    gather: (signal: AbortSignal) => Promise<ResearchSnapshot>,
  ): Promise<void> {
    const deadline = AbortSignal.timeout(options.deadlineMs ?? TEAM_DEADLINE_MS)
    const signal = AbortSignal.any([deadline, job.controller.signal])
    let snapshot: ResearchSnapshot | undefined
    let proposal: ResearchProposal | undefined
    let frozen: FrozenResearch | undefined
    let challenge: ThesisChallenge | undefined
    let outcome = 'source_unavailable'
    try {
      const gathered = await abortable(gather(signal), signal)
      assertResearchSnapshot(gathered, job.request, clock())
      let scheduled: ScheduledReview | undefined
      if (job.trigger !== undefined) {
        const review = gathered.facts.strategy?.scheduled_review
        if (
          review === undefined ||
          gathered.strategyIds.length !== 0 ||
          review.freshness !== 'current' ||
          review.symbol !== job.request.symbol ||
          review.schedule_sha256 !== job.trigger.scheduleSha256 ||
          review.evidence_sha256 !== job.trigger.evidenceSha256 ||
          review.window_end_ms !== job.trigger.windowEndMs
        )
          throw new Error('scheduled_research_scope_changed')
        scheduled = {
          evidenceSha256: job.trigger.evidenceSha256,
          forecastComparison: scheduledForecastError(review),
          followUps: scheduledFollowUpOptions(review),
          verifiedFollowUps: job.verifiedFollowUps,
        }
      }
      snapshot = gathered
      await challenges.reconcile(gathered, job.id, clock(), signal)
      outcome = 'analyst_evidence_incomplete'
      for (let offset = 0; offset < RESEARCH_ROLES.length; offset += ANALYST_BATCH) {
        const batch = RESEARCH_ROLES.slice(offset, offset + ANALYST_BATCH)
        const results = await Promise.allSettled(
          batch.map(async (role) => {
            const receipt = await collectRole(role, gathered, signal, selection, runtime, [], scheduled)
            if (!('role' in receipt)) throw new Error('research_report_missing')
            job.reports.push(receipt)
            job.reports.sort((left, right) => RESEARCH_ROLES.indexOf(left.role) - RESEARCH_ROLES.indexOf(right.role))
          }),
        )
        if (results.some((result) => result.status === 'rejected')) throw new Error(outcome)
      }
      if (job.reports.length !== RESEARCH_ROLES.length) throw new Error(outcome)
      outcome = 'portfolio_proposal_unavailable'
      const output = await collectRole('portfolio', snapshot, signal, selection, runtime, job.reports, scheduled)
      if (!('instrument_id' in output) || clock() >= output.expiry) throw new Error(outcome)
      if (job.trigger === undefined) {
        frozen = freezeResearch(snapshot, job.reports, output, clock())
        store.append(job.id, 'provisional', { jobId: job.id, purpose: 'research_only', frozen_research: frozen })
        outcome = 'independent_challenge_unavailable'
        const independent = await collectRole(
          'challenge',
          snapshot,
          signal,
          selection,
          runtime,
          job.reports,
          undefined,
          frozen,
        )
        if (!('criterion' in independent)) throw new Error(outcome)
        challenge = independent
      }
      proposal = output
    } catch {
      if (cleanupUncertain) outcome = 'research_cleanup_unconfirmed'
      else if (deadline.aborted) outcome = 'research_deadline_elapsed'
      else if (job.controller.signal.aborted) outcome = 'research_interrupted'
    }
    const base = {
      jobId: job.id,
      request: job.request,
      startedAt: job.startedAt,
      completedAt: clock(),
      purpose: 'research_only',
      model: selection,
      prompt_version: job.trigger === undefined ? RESEARCH_TEAM_PROMPT_VERSION : SCHEDULED_RESEARCH_PROMPT_VERSION,
      ...(job.trigger === undefined ? {} : { trigger: job.trigger }),
      ...(job.verifiedFollowUps.length === 0 ? {} : { verified_follow_ups: job.verifiedFollowUps }),
      ...(frozen === undefined
        ? {}
        : { frozen_research: frozen, challenge_prompt_version: RESEARCH_CHALLENGE_PROMPT_VERSION }),
      ...(challenge === undefined ? {} : { thesis_challenge: challenge }),
      snapshot: snapshot ?? null,
      reports: job.reports,
      ...(job.activity === undefined ? {} : { role_activity: job.activity.snapshot() }),
    }
    const result =
      proposal === undefined
        ? { ...base, state: 'failed', reason: outcome, proposal: null }
        : { ...base, state: 'completed', proposal }
    try {
      store.append(job.id, 'terminal', result)
      lastOutcome = proposal === undefined ? 'failed' : 'completed'
    } catch {
      storageFailure = { jobId: job.id, state: 'failed', reason: 'research_record_not_persisted', proposal: null }
      lastOutcome = 'unsealed'
    } finally {
      active = undefined
    }
  }

  function start(
    request: ResearchInstrument,
    gather: (signal: AbortSignal) => Promise<ResearchSnapshot>,
    trigger?: ScheduledResearchTrigger,
    verifiedFollowUps: readonly VerifiedFollowUpEvidence[] = [],
  ) {
    if (disposed || cleanupUncertain || services === undefined) return { ok: false, code: 'research_team_unavailable' }
    if (active !== undefined) return { ok: false, code: 'research_team_busy' }
    const selection = safeSelection(services)
    if (selection === undefined) return { ok: false, code: 'research_model_unavailable' }
    const id = trigger === undefined ? randomUUID() : scheduledJobId(trigger)
    const startedAt = clock()
    try {
      if (trigger !== undefined && store.read(id, 'started') !== undefined)
        return { ok: true, jobId: id, state: 'existing' as const, model: selection }
      store.append(id, 'started', {
        jobId: id,
        request,
        startedAt,
        purpose: 'research_only',
        model: selection,
        ...(trigger === undefined ? {} : { trigger }),
      })
    } catch {
      return { ok: false, code: 'research_store_unavailable' }
    }
    lastStarted = id
    try {
      store.remember(id)
    } catch {
      /* The immutable job and its explicit ID remain readable. */
    }
    const job: ResearchJob = {
      id,
      request,
      selection,
      startedAt,
      controller: new AbortController(),
      reports: [],
      ...(trigger === undefined ? { activity: createResearchRoleActivity() } : {}),
      verifiedFollowUps,
      ...(trigger === undefined ? {} : { trigger }),
    }
    active = job
    work = execute(job, services, selection, gather)
    return { ok: true, jobId: id, state: 'running', model: selection }
  }

  function submit(
    ticket: string,
    value: unknown,
    protocol: 'research' | 'scheduled_review' | 'challenge' = 'research',
  ) {
    const slot = tickets.get(ticket)
    if (slot === undefined || slot.signal.aborted || slot.receipt !== undefined)
      return { ok: false, code: 'research_ticket_inactive' }
    if (
      (slot.role === 'challenge') !== (protocol === 'challenge') ||
      (slot.review !== undefined) !== (protocol === 'scheduled_review')
    )
      return { ok: false, code: 'research_report_invalid' }
    try {
      let receipt: Receipt
      if (slot.role === 'challenge') {
        if (protocol !== 'challenge' || slot.frozen === undefined) throw new Error('invalid_challenge_ticket')
        receipt = validateChallengeForm(value, slot.frozen)
      } else if (slot.role === 'portfolio') {
        const proposal = validateProposal(value, slot.snapshot, clock())
        if (proposal.direction !== 'flat' && !supportsDirectionalReport(slot.snapshot, slot.reports)) {
          throw new Error('research_directional_evidence_missing')
        }
        receipt = proposal
      } else if (slot.review === undefined) receipt = validateAnalyst(slot.role, value, slot.snapshot)
      else
        receipt = validateScheduledAnalyst(
          value,
          slot.snapshot,
          slot.review.evidenceSha256,
          slot.review.forecastComparison,
          slot.review.followUps,
          slot.review.verifiedFollowUps,
        )
      if (JSON.stringify(receipt).toLowerCase().includes(ticket)) throw new Error('research_ticket_in_report')
      slot.receipt = receipt
      slot.activity?.submission(true)
      slot.complete()
      return { ok: true, state: 'accepted' }
    } catch {
      slot.activity?.submission(false)
      return { ok: false, code: 'research_report_invalid' }
    }
  }

  function submitAbstention(ticket: string, value: unknown) {
    const slot = tickets.get(ticket)
    if (slot?.role !== 'portfolio' || supportsDirectionalReport(slot.snapshot, slot.reports)) {
      return { ok: false, code: 'research_ticket_inactive' }
    }
    try {
      return submit(ticket, flatResearchReport(value))
    } catch {
      if (!slot.signal.aborted && slot.receipt === undefined) slot.activity?.submission(false)
      return { ok: false, code: 'research_report_invalid' }
    }
  }

  function status(id: string) {
    if (active?.id === id)
      return { ok: true, jobId: id, state: 'running', model: active.selection, analystReceipts: active.reports.length }
    if (storageFailure?.jobId === id) return { ok: true, ...storageFailure }
    try {
      const result = store.read(id, 'terminal')
      if (result !== undefined)
        return checkedResearchJobRead({
          ok: true,
          ...result,
          follow_up_result: followUps.result(id, result),
          thesis_review: challenges.view(id, result, clock()),
        })
      const started = store.read(id, 'started')
      if (started !== undefined) {
        const provisional = store.read(id, 'provisional')
        return checkedResearchJobRead({
          ok: true,
          ...started,
          state: 'unsealed',
          ...(provisional === undefined
            ? {}
            : {
                frozen_research: provisional.frozen_research,
                thesis_review: challenges.view(id, provisional, clock()),
              }),
        })
      }
      return { ok: false, code: 'research_job_not_found' }
    } catch {
      return { ok: false, code: 'research_record_unavailable' }
    }
  }

  function panelStatus(id: string | undefined): Record<string, unknown> {
    try {
      const selected = id ?? lastStarted ?? store.latest()
      if (selected === undefined) return { ok: true, state: 'empty' }
      if (active?.id !== selected) return status(selected)
      const provisional = store.read(selected, 'provisional')
      return checkedResearchJobRead({
        ok: true,
        state: 'running',
        jobId: selected,
        ...(provisional === undefined
          ? {}
          : {
              frozen_research: provisional.frozen_research,
              thesis_review: challenges.view(selected, provisional, clock()),
            }),
        request: active.request,
        startedAt: active.startedAt,
        model: active.selection,
        reports: active.reports,
        ...(active.activity === undefined ? {} : { role_activity: active.activity.snapshot() }),
        ...(active.trigger === undefined ? {} : { trigger: active.trigger }),
        ...(active.verifiedFollowUps.length === 0 ? {} : { verified_follow_ups: active.verifiedFollowUps }),
        runningRoles: [...tickets.values()]
          .filter((ticket) => ticket.role !== 'challenge')
          .map((ticket) => ticket.role),
      })
    } catch {
      return { ok: false, code: 'research_record_unavailable' }
    }
  }

  async function close(): Promise<void> {
    disposed = true
    active?.controller.abort()
    await work
  }

  function runtimeStatus(): ResearchRuntimeStatus {
    const state = cleanupUncertain
      ? 'blocked'
      : disposed
        ? 'stopping'
        : active !== undefined
          ? 'running'
          : services === undefined
            ? 'not_configured'
            : 'idle'
    return { state, runningRoles: tickets.size, lastOutcome }
  }

  return {
    configure,
    start,
    submit,
    submitAbstention,
    status,
    panelStatus,
    runtimeStatus,
    close,
    reconcileFollowUps: followUps.reconcile,
  }
}
