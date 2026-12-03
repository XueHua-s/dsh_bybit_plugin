import type * as React from 'react'
import type { ResearchRoleActivityView } from './lib/research-role-activity.js'
import type { Translate } from './client-types.js'

/** Show exceptional submission history, without adding counters to an ordinary first-pass success. */
export function renderResearchActivity(
  h: typeof React.createElement,
  activity: ResearchRoleActivityView | null | undefined,
  t: Translate,
  phase: string,
): React.ReactNode {
  // Unknown counts are summarized once on the job, while missing roles retain their unknown phase.
  if (activity == null) return null
  const count = (value: number) =>
    `${activity.capped && value === 255 ? `${t('researchActivityAtLeast')} ` : ''}${value}`
  const parts: string[] = []
  if (activity.submissions > 1 || activity.rejected > 0) {
    parts.push(`${t('researchActivitySubmissions')} ${count(activity.submissions)}`)
    if (activity.rejected > 0) parts.push(`${t('researchActivityRejected')} ${count(activity.rejected)}`)
  } else if (phase === 'attempted' && activity.submissions === 0) parts.push(t('researchActivityNoSubmission'))
  if (activity.turns > 1) parts.push(`${t('researchActivityTurns')} ${count(activity.turns)}`)
  if (activity.capped) parts.push(t('researchActivityCapped'))
  return parts.length === 0 ? null : h('p', { className: 'bq-meta-label' }, parts.join(' · '))
}
