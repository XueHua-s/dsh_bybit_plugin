import type * as React from 'react'
import type { Translate } from './client-types.js'
import type { ChallengeView } from './lib/research-thesis-challenge.js'
import type { ResearchRoleActivityView } from './lib/research-role-activity.js'
import { renderResearchActivity } from './client-research-activity.ts'

const format = (value: number) => `${new Intl.NumberFormat(undefined, { maximumFractionDigits: 3 }).format(value)} bps`

export function renderResearchChallenge(
  h: typeof React.createElement,
  review: ChallengeView | undefined,
  t: Translate,
  lookup: (id: string) => void,
  running = false,
  activity?: ResearchRoleActivityView | null,
): React.ReactNode {
  const phase = activity?.phase ?? (review?.challenge == null ? 'unknown' : 'complete')
  const progress = h('p', { className: 'bq-meta-label' }, t(`researchStage_${phase}`))
  if (review === undefined)
    return h(
      'div',
      { className: 'bq-account-table' },
      h('h3', null, t('researchChallengeTitle')),
      progress,
      renderResearchActivity(h, activity, t, phase),
      h('p', { className: 'bq-meta-label' }, t('researchChallengeLegacy')),
    )
  const { frozen, challenge, outcome, observation } = review
  const criterion = challenge?.criterion
  const code = (digest: string) => h('code', { title: digest }, digest.slice(0, 12))
  return h(
    'div',
    { className: 'bq-account-table bq-research-identity' },
    h('h3', null, t('researchChallengeTitle')),
    progress,
    renderResearchActivity(h, activity, t, phase),
    h('p', { className: 'bq-meta-label' }, `${frozen.version} · ${new Date(frozen.frozen_at_ms).toLocaleString()}`),
    h('p', null, t('researchChallengeProposalDigest'), ' · ', code(frozen.proposal_sha256)),
    h('p', null, t('researchChallengeEvidenceDigest'), ' · ', code(frozen.evidence_sha256)),
    challenge === null ? null : h('p', null, challenge.counter_case),
    criterion === undefined
      ? null
      : h(
          'p',
          null,
          t(`researchChallengeMetric_${criterion.metric}`),
          ` ${criterion.comparator === 'lte' ? '≤' : '≥'} ${format(criterion.threshold_bps)} · ${criterion.horizon_hours} h`,
          ` · ${t('researchChallengeWindow')} ${new Date(criterion.due_at_ms).toLocaleString()} – ${new Date(criterion.observe_until_ms).toLocaleString()}`,
        ),
    challenge === null
      ? null
      : h(
          'p',
          { className: 'bq-meta-label' },
          t('researchExcerptSources'),
          ' · ',
          challenge.evidence_ids.map((id) =>
            h('code', { key: id, title: id }, `${id.split(':')[0]}:${id.split(':')[1]?.slice(0, 12)} `),
          ),
        ),
    h(
      'p',
      { className: 'bq-meta-label' },
      t(challenge === null && running ? 'researchChallengeWaiting' : `researchChallengeOutcome_${outcome}`),
    ),
    observation === undefined
      ? null
      : h(
          'div',
          null,
          h(
            'p',
            null,
            `${t('researchObserved')} ${new Date(observation.observed_at_ms).toLocaleString()} · `,
            code(observation.snapshot_sha256),
          ),
          h(
            'button',
            { type: 'button', onClick: () => lookup(observation.source_job_id) },
            t('researchChallengeSourceJob'),
          ),
          h(
            'p',
            null,
            `${t('researchChallengePassive')} ${format(observation.passive_long_gross_return_bps)} · ${t('researchChallengeCash')} ${format(observation.cash_return_bps)} · ${t('researchChallengeHypothetical')} ${format(observation.hypothetical_proposal_gross_return_bps)}`,
          ),
        ),
    h('p', { className: 'bq-meta-label' }, t('researchChallengeLimits')),
  )
}
