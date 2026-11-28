import type * as React from 'react'
import type { Translate } from './client-types.js'
import { RESEARCH_PANEL_PATH, type ResearchPanelResponse } from './research-panel-contract.ts'

type ResearchView = { id: string; result: ResearchPanelResponse }
const errorLabels: Record<Extract<ResearchPanelResponse, { ok: false }>['code'], string> = {
  disabled: 'researchDisabled',
  invalid_job: 'researchInvalid',
  job_not_found: 'researchNotFound',
  unavailable: 'researchUnavailable',
}

export function researchPanel(react: Pick<typeof React, 'createElement' | 'useEffect' | 'useState'>) {
  const h = react.createElement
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
    const proposal = job?.proposal ?? null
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
            job.reason === null ? null : h('p', { className: 'bq-meta-label' }, t(`researchReason_${job.reason}`)),
            h(
              'ul',
              { className: 'bq-research-roles' },
              job.roles.map(({ role, phase, report }) =>
                h(
                  'li',
                  { key: role },
                  h('strong', null, t(`researchRole_${role}`)),
                  ' · ',
                  h('span', { className: 'bq-meta-label' }, t(`researchStage_${phase}`)),
                  report === null
                    ? null
                    : h(
                        'div',
                        null,
                        h('p', null, h('strong', null, t(`researchStance_${report.stance}`)), ' · ', report.summary),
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
            proposal === null
              ? null
              : h(
                  'div',
                  { className: 'bq-account-table bq-research-identity' },
                  h(
                    'h3',
                    null,
                    t('researchProposal'),
                    ' · ',
                    t(`researchDirection_${proposal.direction}`),
                    proposal.expiry <= Date.now() ? ` · ${t('researchExpired')}` : '',
                  ),
                  h(
                    'p',
                    { className: 'bq-meta-label' },
                    [
                      proposal.strategy_id,
                      `${t('researchExposure')} ${percentage(proposal.target_exposure)}`,
                      `${t('researchConfidence')} ${percentage(proposal.confidence)}`,
                    ]
                      .filter(Boolean)
                      .join(' · '),
                  ),
                  h(
                    'p',
                    { className: 'bq-meta-label' },
                    `${t('researchObserved')} ${date(proposal.data_timestamp)} · ${t('researchExpiry')} ${date(proposal.expiry)}`,
                  ),
                  h('h3', null, t('researchDecisionReason')),
                  h('p', null, proposal.reasoning_summary),
                  h('h3', null, t('researchRiskSummary')),
                  h('p', null, proposal.risk_summary),
                ),
          ),
    )
  }
}
