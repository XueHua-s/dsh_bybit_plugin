/** Validate existing facts and bindings without rewriting legacy JSON or its immutable digest. */
import { assertFiniteResearchJson } from './ai-research-schema.js'
import { researchInstrumentOutput } from './research-report-output.js'
import { validToolArguments } from './tool-arguments.js'
import {
  readFrozenResearch,
  readChallenge,
  projectChallengeView,
  challengeDigest,
} from './research-thesis-challenge.js'
import {
  record,
  RESEARCH_ROLES,
  validateAnalyst,
  validateProposal,
  readForecastComparison,
  type ResearchSnapshot,
  type ResearchRole,
} from './research-team-contract.js'
import { readResearchFollowUp } from './research-follow-up.js'
import { readFollowUpResult } from './research-follow-up-result.js'

function checkSnapshot(value: unknown, expected: unknown): ResearchSnapshot {
  const saved = record(value)
  if (!validToolArguments(researchInstrumentOutput, expected)) throw new Error('invalid_research_instrument_binding')
  const request = record(expected)
  if (saved.symbol !== request.symbol || saved.category !== request.category)
    throw new Error('invalid_research_instrument_binding')
  // A finite arbitrary extension is retained as untrusted data, not promoted to a current-source claim.
  assertFiniteResearchJson(saved.facts)
  return saved as ResearchSnapshot
}

export function assertResearchJobOutput(value: unknown): void {
  const job = record(value)
  const snapshot =
    job.snapshot === undefined || job.snapshot === null ? undefined : checkSnapshot(job.snapshot, job.request)
  const frozen = job.frozen_research === undefined ? undefined : readFrozenResearch(job.frozen_research)
  if (frozen !== undefined) {
    checkSnapshot(frozen.evidence.snapshot, job.request)
    if (job.state === 'completed' && challengeDigest(job.proposal) !== frozen.proposal_sha256)
      throw new Error('invalid_research_proposal_binding')
    if (job.thesis_challenge !== undefined) readChallenge(job.thesis_challenge, frozen)
  }
  if (job.thesis_review !== undefined) projectChallengeView(job.thesis_review)
  if (job.startedAt !== undefined && job.completedAt !== undefined && Number(job.completedAt) < Number(job.startedAt))
    throw new Error('invalid_research_clock')
  if (snapshot !== undefined) {
    if (job.completedAt !== undefined && snapshot.dataTimestamp > Number(job.completedAt))
      throw new Error('invalid_research_clock')
    if (job.proposal !== undefined && job.proposal !== null) {
      const proposal = record(job.proposal)
      const { instrument_id, expiry, data_timestamp, ...fields } = proposal
      // Historical expiry is observed, never compared with today's clock to reject a lawful old report.
      const checked = validateProposal(fields, snapshot, snapshot.dataTimestamp)
      if (
        instrument_id !== checked.instrument_id ||
        expiry !== checked.expiry ||
        data_timestamp !== checked.data_timestamp
      )
        throw new Error('invalid_research_proposal')
    }
    if (Array.isArray(job.reports)) {
      const seen = new Set<ResearchRole>()
      for (const raw of job.reports) {
        const report = record(raw)
        const role = RESEARCH_ROLES.find((name) => name === report.role)
        if (role === undefined || seen.has(role)) throw new Error('invalid_research_report')
        seen.add(role)
        const {
          role: _role,
          scheduled_review_sha256: _sha,
          forecast_comparison,
          research_follow_up,
          reviewed_follow_up: _reviewed,
          ...fields
        } = report
        validateAnalyst(role, fields, snapshot)
        if (forecast_comparison !== undefined) readForecastComparison(forecast_comparison)
        if (research_follow_up !== undefined) {
          const trigger = record(job.trigger)
          const follow = readResearchFollowUp(research_follow_up, Number(trigger.windowEndMs))
          if (job.follow_up_result !== undefined && record(job.follow_up_result).outcome !== 'unavailable')
            readFollowUpResult(job.follow_up_result, follow)
        }
      }
      if (job.state === 'completed' && seen.size !== RESEARCH_ROLES.length)
        throw new Error('incomplete_research_reports')
    }
  }
}

/** Both tool reads and panel reads use the same pure domain checks; stored bytes are never changed. */
export function checkedResearchJobRead<T extends Record<string, unknown>>(value: T): T {
  assertResearchJobOutput(value)
  return value
}
