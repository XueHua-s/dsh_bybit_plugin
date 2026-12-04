import type { ChallengeView } from './lib/research-thesis-challenge.js'
import type { AnalystReport, ResearchInstrument, ResearchProposal, TeamRole } from './lib/research-team-contract.js'
import type { ScheduledResearchTrigger } from './lib/research-team.js'
import type { ResearchFollowUpResultView } from './lib/research-follow-up-result.js'
import type { ResearchRoleActivityView } from './lib/research-role-activity.js'

export const RESEARCH_PANEL_PATH = '/api/bybit-quant/research-team'

export type ResearchPanelRole = {
  role: TeamRole
  phase: 'pending' | 'running' | 'complete' | 'missing' | 'attempted' | 'not_started' | 'unknown'
  report: AnalystReport | null
  activity?: ResearchRoleActivityView | null
}

export type ResearchPanelProposal = Pick<
  ResearchProposal,
  | 'direction'
  | 'strategy_id'
  | 'target_exposure'
  | 'confidence'
  | 'reasoning_summary'
  | 'risk_summary'
  | 'expiry'
  | 'data_timestamp'
>

export type ResearchPanelJob = {
  state: 'running' | 'completed' | 'failed' | 'unsealed'
  jobId: string
  instrument: ResearchInstrument | null
  model: { provider: string; model: string } | null
  startedAt: number | null
  reason: string | null
  roles: ResearchPanelRole[]
  challenge_activity?: ResearchRoleActivityView | null
  proposal: ResearchPanelProposal | null
  /** Frozen portfolio draft retained for audit; never a final suggestion or trading authority. */
  provisional_proposal?: ResearchPanelProposal | null
  thesis_review?: ChallengeView
  trigger?: ScheduledResearchTrigger
  follow_up_result?: ResearchFollowUpResultView
}

export type ResearchPanelResponse =
  | { ok: true; environment: 'testnet'; job: ResearchPanelJob | null }
  | { ok: false; code: 'disabled' | 'invalid_job' | 'job_not_found' | 'unavailable' }
