import type { ResearchFollowUpResult } from './research-follow-up-result.js'
import type { ResearchFollowUp } from './research-follow-up.js'
import { MAX_VERIFIED_FOLLOW_UPS, RESEARCH_ID, record } from './research-team-contract.js'

const SHA256 = /^[a-f0-9]{64}$/u

export type VerifiedFollowUpCitation = {
  source_job_id: string
  result_record_sha256: string
  observed_evidence_sha256: string
  outcome: ResearchFollowUpResult['outcome']
}

export type VerifiedFollowUpEvidence = {
  citation: VerifiedFollowUpCitation
  plan_evidence_sha256: string
  plan_window_end_ms: number
  check: ResearchFollowUp['check']
  result: ResearchFollowUpResult
}

function comparisonKey({ check, result }: VerifiedFollowUpEvidence): string {
  const source = `${result.observed_evidence_sha256}:${check.kind}`
  if (check.kind !== 'cohort_return') return source
  return `${source}:${check.strategy_id}:${check.version}:${check.evaluation_ref}:${check.opening_regime}`
}

function compareEvidence(a: VerifiedFollowUpEvidence, b: VerifiedFollowUpEvidence): number {
  const recent =
    b.result.observed_window_end_ms - a.result.observed_window_end_ms || b.plan_window_end_ms - a.plan_window_end_ms
  if (recent !== 0) return recent
  if (a.result.outcome !== b.result.outcome) return a.result.outcome === 'not_met' ? -1 : 1
  return a.citation.source_job_id.localeCompare(b.citation.source_job_id)
}

/** Keep recent distinct observations and prefer the newer plan when they reuse the same evidence. */
export function retainVerifiedFollowUp(entries: VerifiedFollowUpEvidence[], candidate: VerifiedFollowUpEvidence): void {
  const key = comparisonKey(candidate)
  const duplicate = entries.findIndex((entry) => comparisonKey(entry) === key)
  const existing = entries[duplicate]
  if (existing !== undefined) {
    if (compareEvidence(candidate, existing) >= 0) return
    entries.splice(duplicate, 1)
  }
  entries.push(candidate)
  entries.sort(compareEvidence)
  if (entries.length > MAX_VERIFIED_FOLLOW_UPS) entries.pop()
}

export function readVerifiedFollowUpCitation(value: unknown): VerifiedFollowUpCitation {
  const { source_job_id, result_record_sha256, observed_evidence_sha256, outcome } = record(value)
  if (
    typeof source_job_id !== 'string' ||
    !RESEARCH_ID.test(source_job_id) ||
    typeof result_record_sha256 !== 'string' ||
    !SHA256.test(result_record_sha256) ||
    typeof observed_evidence_sha256 !== 'string' ||
    !SHA256.test(observed_evidence_sha256) ||
    (outcome !== 'met' && outcome !== 'not_met')
  )
    throw new Error('invalid_verified_follow_up_citation')
  return { source_job_id, result_record_sha256, observed_evidence_sha256, outcome }
}
