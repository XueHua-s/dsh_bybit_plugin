import { renderResearchChallenge } from './client-research-challenge.ts'
import type * as React from 'react'
import { renderResearchActivity } from './client-research-activity.ts'
import { repositoryEvidencePanel } from './client-repository-evidence.ts'
import type { Translate } from './client-types.js'
import type { ResearchFollowUp } from './lib/research-follow-up.js'
import type { ResearchFollowUpResult, ResearchFollowUpResultView } from './lib/research-follow-up-result.js'
import {
  RESEARCH_PANEL_PATH,
  type ResearchPanelProposal,
  type ResearchPanelResponse,
} from './research-panel-contract.ts'

type ResearchView = { id: string; result: ResearchPanelResponse }
const errorLabels: Record<Extract<ResearchPanelResponse, { ok: false }>['code'], string> = {
  disabled: 'researchDisabled',
  invalid_job: 'researchInvalid',
  job_not_found: 'researchNotFound',
  unavailable: 'researchUnavailable',
}
const forecastErrorFormat = new Intl.NumberFormat(undefined, { maximumSignificantDigits: 6 })

function followUpCriteria(check: ResearchFollowUp['check'], t: Translate): string {
  switch (check.kind) {
    case 'forecast':
      return `${t('researchFollowUpSameModel')} ${check.model_version_sha256.slice(0, 12)} · ${check.paired_samples} ${t('researchForecastSamples')} · ${t('researchFollowUpForecastTarget')}`
    case 'signed_coverage':
      return `${t('researchFollowUpCompleteCoverage')} · ${t('researchFollowUpAtLeast')} ${check.minimum_attributed_closures} ${t('researchFollowUpAttributedCloses')}`
    case 'cohort_return':
      return [
        `${check.strategy_id} ${check.version} · ${check.evaluation_ref.slice(7, 19)} · ${check.opening_regime}`,
        `${t('researchFollowUpCompleteCoverage')} · ${check.window_ms / 3_600_000} h`,
        `${t('researchFollowUpAtLeast')} ${check.minimum_closed_positions} ${t('researchFollowUpAttributedCloses')}`,
        `${t('researchFollowUpNetReturn')} ≥ ${check.minimum_net_return_bps} bps`,
      ].join(' · ')
  }
}

function followUpObservation(observation: ResearchFollowUpResult['observation'], t: Translate): string {
  switch (observation.kind) {
    case 'forecast': {
      const metrics = observation.comparison
      const model = forecastErrorFormat.format(Number(metrics.model_mae_bps))
      const baseline = forecastErrorFormat.format(Number(metrics.baseline_mae_bps))
      return `${t('researchForecastMae')} · ${t('researchForecastModel')} ${model} bps · ${t('researchForecastBaseline')} ${baseline} bps · ${metrics.samples} ${t('researchForecastSamples')}`
    }
    case 'signed_coverage': {
      const count = observation.count_is_complete ? '' : `${t('researchFollowUpAtLeast')} `
      return `${t('researchFollowUpCompleteCoverage')} · ${count}${observation.attributed_closures} ${t('researchFollowUpAttributedCloses')}`
    }
    case 'cohort_return':
      return `${observation.closed_positions} ${t('researchFollowUpAttributedCloses')} · ${t('researchFollowUpNetReturn')} ${observation.net_return_bps} bps`
  }
}

export function researchPanel(react: Pick<typeof React, 'createElement' | 'useEffect' | 'useState'>) {
  const h = react.createElement
  const RepositoryEvidencePanel = repositoryEvidencePanel(react)

  function renderOutcome(result: ResearchFollowUpResultView | undefined, t: Translate) {
    const label = t(`researchFollowUpResult_${result?.outcome ?? 'pending'}`)
    const props = { className: 'bq-meta-label' }
    if (result === undefined || result.outcome === 'unavailable') return h('p', props, label)
    return h(
      'p',
      props,
      label,
      ` · ${new Date(result.observed_window_end_ms).toLocaleString()} · `,
      h('code', { title: result.observed_evidence_sha256 }, result.observed_evidence_sha256.slice(0, 12)),
      ` · ${followUpObservation(result.observation, t)}`,
    )
  }

  return function ResearchPanel({ t }: { t: Translate }) {
    const [open, setOpen] = react.useState(false)
    const [input, setInput] = react.useState('')
    const [jobId, selectJob] = react.useState('')
    const [view, setView] = react.useState<ResearchView | null>(null)
    const [refresh, requestRefresh] = react.useState(0)

    react.useEffect(() => {
      if (!open) return
      const controller = new AbortController()
      let timer: ReturnType<typeof setTimeout> | undefined
      const search = jobId === '' ? '' : `?${new URLSearchParams({ job: jobId })}`
      async function read() {
        let result: ResearchPanelResponse
        try {
          const response = await fetch(`${RESEARCH_PANEL_PATH}${search}`, {
            cache: 'no-store',
            credentials: 'same-origin',
            redirect: 'error',
            headers: { accept: 'application/json' },
            signal: AbortSignal.any([controller.signal, AbortSignal.timeout(5_000)]),
          })
          result = (await response.json()) as ResearchPanelResponse
          if (
            result.ok !== response.ok ||
            (result.ok && (result.environment !== 'testnet' || (jobId !== '' && result.job?.jobId !== jobId)))
          )
            throw new Error('unexpected_research_response')
        } catch {
          result = { ok: false, code: 'unavailable' }
        }
        if (controller.signal.aborted) return
        setView({ id: jobId, result })
        if (!result.ok && result.code !== 'unavailable') return
        timer = setTimeout(() => void read(), 4_000)
      }
      void read()
      return () => {
        controller.abort()
        clearTimeout(timer)
      }
    }, [open, jobId, refresh])

    const result = view?.id === jobId ? view.result : null
    const job = result?.ok ? result.job : null
    const proposal = job?.state === 'completed' ? job.proposal : null
    const provisional = job?.state !== 'completed' ? (job?.provisional_proposal ?? null) : null
    const status =
      result === null
        ? 'loading'
        : !result.ok
          ? (errorLabels[result.code] ?? 'researchUnavailable')
          : job === null
            ? 'researchEmpty'
            : `research_${job.state}`
    const date = (time: number) => new Date(time).toLocaleString()
    const percentage = (amount: number) => `${(100 * amount).toFixed(1)}%`
    function renderProposal(value: ResearchPanelProposal, draft: boolean) {
      return h(
        'div',
        { className: 'bq-account-table bq-research-identity' },
        h(
          'h3',
          null,
          t(draft ? 'researchProvisionalProposal' : 'researchProposal'),
          ' · ',
          t(`researchDirection_${value.direction}`),
          value.expiry <= Date.now() ? ` · ${t('researchExpired')}` : '',
        ),
        draft
          ? h(
              'p',
              { className: 'bq-meta-label' },
              t(job?.state === 'running' ? 'researchDraftReviewPending' : 'researchDraftUnfinished'),
            )
          : null,
        h(
          'p',
          { className: 'bq-meta-label' },
          [
            value.strategy_id,
            `${t('researchExposure')} ${percentage(value.target_exposure)}`,
            `${t('researchConfidence')} ${percentage(value.confidence)}`,
          ]
            .filter(Boolean)
            .join(' · '),
        ),
        h(
          'p',
          { className: 'bq-meta-label' },
          `${t('researchObserved')} ${date(value.data_timestamp)} · ${t('researchExpiry')} ${date(value.expiry)}`,
        ),
        h('h3', null, t(draft ? 'researchDraftReason' : 'researchDecisionReason')),
        h('p', null, value.reasoning_summary),
        h('h3', null, t('researchRiskSummary')),
        h('p', null, value.risk_summary),
      )
    }
    function lookup(id: string) {
      selectJob(id)
      setView(null)
      requestRefresh((value) => value + 1)
    }

    return h(
      'details',
      {
        className: 'bq-card bq-research',
        onToggle: (event: React.SyntheticEvent<HTMLDetailsElement>) => setOpen(event.currentTarget.open),
      },
      h('summary', { className: 'bq-instrument-title' }, t('researchTitle')),
      h(
        'form',
        {
          className: 'bq-research-form',
          onSubmit: (event: React.FormEvent<HTMLFormElement>) => {
            event.preventDefault()
            lookup(input.trim().toLowerCase())
          },
        },
        h(
          'label',
          { className: 'bq-field' },
          h('span', { className: 'bq-label' }, t('researchJobLabel')),
          h('input', {
            className: 'bq-input',
            type: 'text',
            spellCheck: false,
            maxLength: 36,
            value: input,
            onChange: (event: React.ChangeEvent<HTMLInputElement>) => setInput(event.target.value),
          }),
        ),
        h('button', { className: 'bq-button', type: 'submit', disabled: input.trim() === '' }, t('researchFindJob')),
        h(
          'button',
          {
            className: 'bq-button',
            type: 'button',
            onClick: () => {
              setInput('')
              lookup('')
            },
          },
          t('researchLatest'),
        ),
      ),
      h('p', { role: 'status', className: 'bq-meta-label' }, t(status)),
      h(RepositoryEvidencePanel, { t, active: open }),
      job === null
        ? null
        : h(
            'div',
            null,
            h(
              'div',
              { className: 'bq-meta-value bq-research-identity' },
              [
                job.instrument?.symbol,
                job.instrument === null
                  ? null
                  : t(job.instrument.category === 'spot' ? 'instrumentSpot' : 'instrumentPerpetual'),
                job.model === null ? null : `${job.model.provider} / ${job.model.model}`,
                job.startedAt === null ? null : date(job.startedAt),
              ]
                .filter(Boolean)
                .join(' · '),
            ),
            h('code', { className: 'bq-research-identity' }, job.jobId),
            job.trigger === undefined
              ? null
              : h(
                  'p',
                  { className: 'bq-meta-label' },
                  `${t('researchScheduledWindow')} · ${date(job.trigger.windowEndMs)} · `,
                  h('code', { title: job.trigger.evidenceSha256 }, job.trigger.evidenceSha256.slice(0, 12)),
                ),
            job.reason === null ? null : h('p', { className: 'bq-meta-label' }, t(`researchReason_${job.reason}`)),
            job.roles.some((role) => role.activity == null) || job.challenge_activity == null
              ? h('p', { className: 'bq-meta-label' }, t('researchActivityUnknownCounts'))
              : null,
            h(
              'ul',
              { className: 'bq-research-roles' },
              job.roles.map(({ role, phase, report, activity }) =>
                h(
                  'li',
                  { key: role },
                  h('strong', null, t(`researchRole_${role}`)),
                  ' · ',
                  h(
                    'span',
                    { className: 'bq-meta-label' },
                    t(`researchStage_${phase === 'missing' && activity == null ? 'unknown' : phase}`),
                  ),
                  renderResearchActivity(h, activity, t, phase),
                  report === null
                    ? null
                    : h(
                        'div',
                        null,
                        h('p', null, h('strong', null, t(`researchStance_${report.stance}`)), ' · ', report.summary),
                        report.forecast_comparison === undefined
                          ? null
                          : h(
                              'p',
                              { className: 'bq-meta-label' },
                              `${t('researchForecastMae')} · ${t('researchForecastModel')} `,
                              h(
                                'span',
                                { title: report.forecast_comparison.model_mae_bps },
                                `${forecastErrorFormat.format(Number(report.forecast_comparison.model_mae_bps))} bps`,
                              ),
                              ` · ${t('researchForecastBaseline')} `,
                              h(
                                'span',
                                { title: report.forecast_comparison.baseline_mae_bps },
                                `${forecastErrorFormat.format(Number(report.forecast_comparison.baseline_mae_bps))} bps`,
                              ),
                              ` · ${report.forecast_comparison.samples} ${t('researchForecastSamples')}`,
                            ),
                        report.research_follow_up === undefined
                          ? null
                          : h(
                              'div',
                              null,
                              h(
                                'p',
                                null,
                                h('strong', null, t('researchFollowUp')),
                                ' · ',
                                report.research_follow_up.reason,
                              ),
                              h(
                                'p',
                                { className: 'bq-meta-label' },
                                `${t('researchFollowUpWindow')} ${date(report.research_follow_up.check.not_before_end_ms)} · ${followUpCriteria(report.research_follow_up.check, t)}`,
                              ),
                              job.state === 'completed' ? renderOutcome(job.follow_up_result, t) : null,
                            ),
                        report.reviewed_follow_up === undefined
                          ? null
                          : h(
                              'p',
                              { className: 'bq-meta-label' },
                              `${t('researchReviewedFollowUp')} · ${t(`researchFollowUpResult_${report.reviewed_follow_up.outcome}`)} · `,
                              h(
                                'button',
                                {
                                  type: 'button',
                                  title: report.reviewed_follow_up.result_record_sha256,
                                  onClick: () => lookup(report.reviewed_follow_up?.source_job_id ?? ''),
                                },
                                t('researchOpenReviewedFollowUp'),
                              ),
                              ' · ',
                              report.reviewed_follow_up.implication,
                            ),
                        report.limitations.map((limitation, index) =>
                          h('p', { key: index, className: 'bq-meta-label' }, limitation),
                        ),
                        report.evidence_refs.length === 0
                          ? null
                          : h(
                              'p',
                              { className: 'bq-meta-label' },
                              `${t('researchExcerptSources')} · ${report.evidence_refs.map((ref) => t(`researchRole_${ref}`)).join(' · ')}`,
                            ),
                      ),
                ),
              ),
            ),
            renderResearchChallenge(h, job.thesis_review, t, lookup, job.state === 'running', job.challenge_activity),
            proposal === null
              ? h('p', { className: 'bq-meta-label' }, t('researchNoFinalProposal'))
              : renderProposal(proposal, false),
            provisional === null ? null : renderProposal(provisional, true),
          ),
    )
  }
}
