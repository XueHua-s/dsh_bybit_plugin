import { exactKeys, record, RESEARCH_ROLES, type TeamRole } from './research-team-contract.js'

export const RESEARCH_ACTIVITY_VERSION = 'research-role-activity-v1'
export const RESEARCH_ACTIVITY_CAP = 255
const roles = [...RESEARCH_ROLES, 'portfolio', 'challenge'] as const
type Role = TeamRole | 'challenge'
type Activity = {
  role: Role
  state: 'not_started' | 'running' | 'finished'
  turns: number
  submissions: number
  accepted: number
  rejected: number
  capped: boolean
}
export type ResearchRoleActivityView = Omit<Activity, 'state'> & {
  phase: 'pending' | 'running' | 'complete' | 'attempted' | 'not_started'
}
export type ResearchRoleRecorder = {
  turn(): void
  submission(accepted: boolean): void
  finish(): void
}

/** Counts only the owning role's observed calls; never receives payloads or tickets. */
export function createResearchRoleActivity() {
  const rows: Activity[] = roles.map((entryRole) => ({
    role: entryRole,
    state: 'not_started',
    turns: 0,
    submissions: 0,
    accepted: 0,
    rejected: 0,
    capped: false,
  }))
  function role(name: Role): ResearchRoleRecorder {
    const row = rows.find((entry) => entry.role === name)!
    row.state = 'running'
    let finished = false
    function increment(field: 'turns' | 'submissions' | 'rejected') {
      if (row[field] === RESEARCH_ACTIVITY_CAP) row.capped = true
      else row[field] += 1
    }
    return {
      turn() {
        if (!finished) increment('turns')
      },
      submission(accepted) {
        if (finished || row.accepted !== 0) return
        increment('submissions')
        if (accepted) row.accepted = 1
        else increment('rejected')
      },
      finish() {
        finished = true
        row.state = 'finished'
      },
    }
  }
  return {
    role,
    snapshot: () => ({ version: RESEARCH_ACTIVITY_VERSION, roles: rows.map((row) => ({ ...row })) }),
  }
}

function count(value: unknown, cap = RESEARCH_ACTIVITY_CAP): number {
  if (typeof value !== 'number' || !Number.isSafeInteger(value) || value < 0 || value > cap)
    throw new Error('invalid_research_activity')
  return value
}

/** Missing, malformed or unsealed history stays unknown; accepted reports remain separately readable. */
export function projectResearchRoleActivity(
  value: unknown,
  jobState: 'running' | 'completed' | 'failed' | 'unsealed',
  publishedReceipts: ReadonlySet<ResearchRoleActivityView['role']>,
): ResearchRoleActivityView[] | undefined {
  if (value === undefined || jobState === 'unsealed') return undefined
  try {
    const source = record(value)
    exactKeys(source, ['version', 'roles'])
    if (
      source.version !== RESEARCH_ACTIVITY_VERSION ||
      !Array.isArray(source.roles) ||
      source.roles.length !== roles.length
    )
      return undefined
    return source.roles.flatMap((item, index) => {
      const row = record(item)
      exactKeys(row, ['role', 'state', 'turns', 'submissions', 'accepted', 'rejected', 'capped'])
      const role = roles[index]!
      if (
        row.role !== role ||
        typeof row.state !== 'string' ||
        !['not_started', 'running', 'finished'].includes(row.state) ||
        typeof row.capped !== 'boolean'
      )
        throw new Error('invalid_research_activity')
      if (row.state === 'running' && jobState !== 'running') throw new Error('invalid_research_activity')
      const turns = count(row.turns),
        submissions = count(row.submissions),
        accepted = count(row.accepted, 1),
        rejected = count(row.rejected)
      if (accepted > submissions || rejected > submissions || (!row.capped && submissions !== accepted + rejected))
        throw new Error('invalid_research_activity')
      if (row.capped && ![turns, submissions, rejected].includes(RESEARCH_ACTIVITY_CAP))
        throw new Error('invalid_research_activity')
      if (row.state === 'not_started' && (turns + submissions + accepted + rejected !== 0 || row.capped))
        throw new Error('invalid_research_activity')
      const published = publishedReceipts.has(role)
      // An observed submit is not a published report. Keep the in-flight cleanup/publish window running.
      if (published !== (accepted === 1) && !(jobState === 'running' && row.state === 'running' && !published))
        return []
      const phase = published
        ? 'complete'
        : row.state === 'running'
          ? 'running'
          : row.state === 'finished'
            ? 'attempted'
            : jobState === 'running'
              ? 'pending'
              : 'not_started'
      return [{ role, phase, turns, submissions, accepted, rejected, capped: row.capped }]
    })
  } catch {
    return undefined
  }
}
