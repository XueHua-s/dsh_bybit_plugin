import type { ScheduledResearchReview } from '@bybit-quant/quant-api-client'
import { retainVerifiedFollowUp, type VerifiedFollowUpEvidence } from './research-follow-up-evidence.js'
import { assessFollowUp, readFollowUpResult, type ResearchFollowUpResultView } from './research-follow-up-result.js'
import { readResearchFollowUp, type ResearchFollowUp } from './research-follow-up.js'
import { record } from './research-team-contract.js'
import type { createResearchStore } from './research-team-store.js'

const SHA256 = /^[a-f0-9]{64}$/u
const SYMBOL = /^[A-Z0-9]{1,24}USDT$/u
const MAX_CLOCK = 8.64e15
type Store = ReturnType<typeof createResearchStore>
type Plan = {
  recordSha256: string
  evidenceSha256: string
  scheduleSha256: string
  symbol: string
  windowEndMs: number
  completedAt: number
  followUp: ResearchFollowUp
}

function completedPlan(terminal: Record<string, unknown>): Plan | undefined {
  if (terminal.state !== 'completed' || terminal.purpose !== 'research_only' || terminal.trigger === undefined)
    return undefined
  if (!Array.isArray(terminal.reports)) throw new Error('invalid_follow_up_plan')
  const strategy = terminal.reports.map(record).filter((report) => report.role === 'strategy')
  const report = strategy[0]
  if (strategy.length !== 1 || report?.research_follow_up === undefined) return undefined
  const trigger = record(terminal.trigger)
  const request = record(terminal.request)
  const { evidenceSha256, scheduleSha256, windowEndMs } = trigger
  const { completedAt, record_sha256: recordSha256 } = terminal
  const { symbol } = request
  if (
    typeof recordSha256 !== 'string' ||
    !SHA256.test(recordSha256) ||
    typeof evidenceSha256 !== 'string' ||
    !SHA256.test(evidenceSha256) ||
    typeof scheduleSha256 !== 'string' ||
    !SHA256.test(scheduleSha256) ||
    report.scheduled_review_sha256 !== evidenceSha256 ||
    typeof windowEndMs !== 'number' ||
    !Number.isSafeInteger(windowEndMs) ||
    windowEndMs <= 0 ||
    typeof completedAt !== 'number' ||
    !Number.isSafeInteger(completedAt) ||
    completedAt <= windowEndMs ||
    completedAt > MAX_CLOCK ||
    typeof symbol !== 'string' ||
    !SYMBOL.test(symbol) ||
    request.category !== 'linear'
  )
    throw new Error('invalid_follow_up_plan')
  return {
    recordSha256,
    evidenceSha256,
    scheduleSha256,
    symbol,
    windowEndMs,
    completedAt,
    followUp: readResearchFollowUp(report.research_follow_up, windowEndMs),
  }
}

function scope(schedule: string, symbol: string): string {
  return `${schedule}:${symbol}`
}

function boundEvidence(id: string, saved: Record<string, unknown>, plan: Plan): VerifiedFollowUpEvidence {
  const { record_sha256: resultSha256 } = saved
  if (
    typeof resultSha256 !== 'string' ||
    !SHA256.test(resultSha256) ||
    saved.plan_record_sha256 !== plan.recordSha256 ||
    saved.plan_evidence_sha256 !== plan.evidenceSha256
  )
    throw new Error('invalid_follow_up_binding')
  const result = readFollowUpResult(saved.result, plan.followUp)
  if (result.observed_evidence_sha256 === plan.evidenceSha256 || result.observed_recorded_at_ms < plan.completedAt)
    throw new Error('invalid_follow_up_binding')
  return {
    citation: {
      source_job_id: id,
      result_record_sha256: resultSha256,
      observed_evidence_sha256: result.observed_evidence_sha256,
      outcome: result.outcome,
    },
    plan_evidence_sha256: plan.evidenceSha256,
    plan_window_end_ms: plan.windowEndMs,
    check: plan.followUp.check,
    result,
  }
}

type EvidenceForReview = (review: ScheduledResearchReview) => readonly VerifiedFollowUpEvidence[]
const emptyEvidence: EvidenceForReview = () => []

/** Reconcile immutable follow-up evidence without invoking the research agents. */
export function createResearchFollowUpTracker(store: Store) {
  let checked: { stamp: bigint | undefined; reviews: string; evidenceFor: EvidenceForReview } | undefined

  function readOrResolve(id: string, plan: Plan, review: ScheduledResearchReview, now: number) {
    const saved = store.read(id, 'follow-up')
    if (
      saved !== undefined ||
      review.evidence_sha256 === plan.evidenceSha256 ||
      review.recorded_at_ms < plan.completedAt
    )
      return saved
    const result = assessFollowUp(review, plan.followUp, now)
    if (result === undefined) return undefined
    try {
      store.append(id, 'follow-up', {
        jobId: id,
        plan_record_sha256: plan.recordSha256,
        plan_evidence_sha256: plan.evidenceSha256,
        result,
      })
    } catch (error: unknown) {
      if (!(error instanceof Error && 'code' in error && error.code === 'EEXIST')) throw error
    }
    return store.read(id, 'follow-up')
  }

  async function reconcile(
    reviews: readonly ScheduledResearchReview[],
    now: number,
    signal: AbortSignal,
  ): Promise<EvidenceForReview> {
    const current = reviews.filter((review) => review.recorded_at_ms <= now && now < review.valid_until_ms)
    if (current.length === 0 || signal.aborted) return emptyEvidence
    const scopes = new Map(current.map((review) => [scope(review.schedule_sha256, review.symbol), review]))
    const fingerprint = JSON.stringify([...scopes].map(([key, review]) => `${key}:${review.evidence_sha256}`).sort())
    const stamp = store.stamp()
    if (checked?.reviews === fingerprint && checked.stamp === stamp) return checked.evidenceFor
    const projected = new Map<string, VerifiedFollowUpEvidence[]>()
    let retry = false
    for await (const id of store.terminalIds(signal)) {
      if (signal.aborted) return emptyEvidence
      try {
        const terminal = store.read(id, 'terminal')
        const plan = terminal === undefined ? undefined : completedPlan(terminal)
        if (plan === undefined) continue
        const key = scope(plan.scheduleSha256, plan.symbol)
        const review = scopes.get(key)
        if (review === undefined) continue
        const saved = readOrResolve(id, plan, review, now)
        if (saved === undefined) continue
        const entry = boundEvidence(id, saved, plan)
        if (
          entry.result.observed_window_end_ms > review.window_end_ms ||
          entry.result.observed_recorded_at_ms > review.recorded_at_ms ||
          (entry.check.kind === 'forecast' && entry.check.model_version_sha256 !== review.model_version_sha256)
        )
          continue
        const entries = projected.get(key) ?? []
        retainVerifiedFollowUp(entries, entry)
        projected.set(key, entries)
      } catch (error: unknown) {
        // Invalid records cannot supply evidence. Retry filesystem failures before claiming a new job.
        if (error instanceof Error && 'code' in error && error.code !== 'ELOOP') retry = true
      }
    }
    if (signal.aborted) return emptyEvidence
    if (retry) throw new Error('research_follow_up_evidence_unavailable')
    const evidenceFor: EvidenceForReview = (review) => {
      const key = scope(review.schedule_sha256, review.symbol)
      return scopes.get(key)?.evidence_sha256 === review.evidence_sha256 ? (projected.get(key) ?? []) : []
    }
    if (stamp === store.stamp()) checked = { stamp, reviews: fingerprint, evidenceFor }
    return evidenceFor
  }

  function result(id: string, terminal: Record<string, unknown>): ResearchFollowUpResultView | undefined {
    try {
      const saved = store.read(id, 'follow-up')
      if (saved === undefined) return undefined
      const plan = completedPlan(terminal)
      return plan === undefined ? { outcome: 'unavailable' } : boundEvidence(id, saved, plan).result
    } catch {
      return { outcome: 'unavailable' }
    }
  }

  return { reconcile, result }
}
