import type * as React from 'react'
import type { Translate } from './client-types.js'
import { RISK_PANEL_PATH, type RiskDashboard, type RiskEnvironment } from './risk-panel-contract.ts'

export type PrepareEmergency = (environment: RiskEnvironment) => boolean

export function emergencyDraft(environment: RiskEnvironment): string {
  return `Request an emergency stop using quant_emergency_stop with environment "${environment}". Ask for the required one-time approval. Do not open or close positions.`
}

export function prepareRiskDraft(ctx: { get?: (name: 'uiWorkspace') => unknown }): PrepareEmergency {
  return (environment) => {
    const workspace = ctx.get?.('uiWorkspace')
    if (
      typeof workspace !== 'object' ||
      workspace === null ||
      !('startSession' in workspace) ||
      typeof workspace.startSession !== 'function'
    )
      return false
    try {
      workspace.startSession(undefined, { prompt: emergencyDraft(environment), whenDraftExists: 'append' })
      return true
    } catch {
      return false
    }
  }
}

const amount = (value: string | null) => (value === null ? '—' : `${value} USDT`)
const percent = (value: string) =>
  `${new Intl.NumberFormat(undefined, { style: 'percent', maximumFractionDigits: 6 }).format(Number(value))}`

export function riskPanel(react: Pick<typeof React, 'createElement' | 'useEffect' | 'useState'>) {
  const h = react.createElement
  const facts = (rows: Array<[string, string | number]>, t: Translate) =>
    h(
      'div',
      { className: 'bq-kv bq-account-values' },
      rows.map(([key, value]) =>
        h(
          'div',
          { key, className: 'bq-kv-item' },
          h('span', { className: 'bq-meta-label' }, t(key)),
          h('strong', null, value),
        ),
      ),
    )
  function observed(native: NonNullable<RiskDashboard['native']>, t: Translate) {
    const limits = native.limits
    const exposure = native.exposure
    const reference = native.environment === 'internal_paper' ? native.reference : undefined
    return h(
      'div',
      { className: 'bq-account-table' },
      native.protected
        ? h(
            'p',
            { role: 'status', className: 'bq-meta-label' },
            t('riskProtected'),
            native.protection_reason === null ? '' : ` · ${native.protection_reason}`,
          )
        : null,
      h('h3', null, t('riskPolicy')),
      limits === null
        ? h('p', { className: 'bq-empty' }, t('riskNoPolicy'))
        : facts(
            [
              ['riskMaxPosition', amount(limits.max_position_usdt)],
              ['riskLeverage', `${limits.max_leverage}×`],
              ['riskMaxDailyLoss', percent(limits.max_daily_loss_fraction)],
              ['riskMaxDrawdown', percent(limits.max_drawdown_fraction)],
              ['riskMaxExposure', amount(limits.max_account_exposure_usdt)],
            ],
            t,
          ),
      h('h3', null, t('riskExposure')),
      exposure === null
        ? h('p', { className: 'bq-empty' }, t('riskNoExposure'))
        : facts(
            [
              ['riskPositionCount', exposure.position_count],
              ['riskGrossPosition', amount(exposure.gross_position_usdt)],
              ['riskNetPosition', amount(exposure.net_position_usdt)],
              ['riskReserved', amount(exposure.reserved_usdt)],
              ['riskEquity', amount(exposure.equity_usdt)],
              ['riskDailyLoss', amount(exposure.daily_loss_usdt)],
              ['riskDrawdown', amount(exposure.drawdown_usdt)],
            ],
            t,
          ),
      reference === undefined
        ? null
        : h(
            'div',
            null,
            h('h3', null, t('riskPaperReference')),
            reference === null
              ? h('p', { className: 'bq-empty' }, t('riskNoReference'))
              : facts(
                  [
                    [
                      'riskPaperDay',
                      new Date(reference.utc_day_start_ms).toLocaleDateString(undefined, { timeZone: 'UTC' }),
                    ],
                    ['riskPaperDailyReference', amount(reference.daily_reference_usdt)],
                    ['riskPaperPeak', amount(reference.peak_equity_usdt)],
                    ['riskPaperLastEquity', amount(reference.last_equity_usdt)],
                    ['riskEventAt', new Date(reference.observed_at_ms).toLocaleString()],
                  ],
                  t,
                ),
          ),
      h('h3', null, t('riskEvents')),
      native.events.length === 0
        ? h('p', { className: 'bq-empty' }, t('riskEventEmpty'))
        : h(
            'ul',
            { className: 'bq-research-roles' },
            native.events.map((event, index) =>
              h(
                'li',
                { key: `${event.at_ms}:${event.code}:${index}` },
                h('strong', null, t(`riskKind_${event.kind}`)),
                ' · ',
                event.code,
                h(
                  'p',
                  { className: 'bq-meta-label' },
                  [
                    event.at_ms === null ? null : new Date(event.at_ms).toLocaleString(),
                    'generation' in event ? `${t('riskGeneration')} ${event.generation}` : null,
                    event.symbol,
                  ]
                    .filter(Boolean)
                    .join(' · '),
                ),
                'reasons' in event && event.reasons.length > 0
                  ? h('p', { className: 'bq-meta-label' }, event.reasons.join(' · '))
                  : null,
              ),
            ),
          ),
    )
  }
  return function RiskPanel({
    t,
    prepareEmergency,
  }: {
    t: Translate
    prepareEmergency?: PrepareEmergency | undefined
  }) {
    const [open, setOpen] = react.useState(false)
    const [refresh, refreshNow] = react.useState(0)
    const [view, setView] = react.useState<RiskDashboard | 'unavailable' | null>(null)
    const [draftFallback, setDraftFallback] = react.useState<string | null>(null)

    react.useEffect(() => {
      if (!open) return
      const controller = new AbortController()
      let timer: ReturnType<typeof setTimeout> | undefined
      async function observe() {
        try {
          const response = await fetch(RISK_PANEL_PATH, {
            credentials: 'same-origin',
            cache: 'no-store',
            redirect: 'error',
            headers: { accept: 'application/json' },
            signal: AbortSignal.any([controller.signal, AbortSignal.timeout(5_000)]),
          })
          if (!response.ok) throw new Error('risk_unavailable')
          const data = (await response.json()) as RiskDashboard
          if (
            !['testnet', 'mainnet', 'internal_paper'].includes(data.environment) ||
            (data.native !== null && data.native.environment !== data.environment)
          )
            throw new Error('risk_scope')
          if (!controller.signal.aborted) setView(data)
        } catch {
          if (!controller.signal.aborted) setView('unavailable')
        }
        if (!controller.signal.aborted) timer = setTimeout(() => void observe(), 8_000)
      }
      void observe()
      return () => {
        controller.abort()
        clearTimeout(timer)
      }
    }, [open, refresh])

    const data = view !== 'unavailable' ? view : null
    const env = data?.environment
    const environmentLabel = env === 'mainnet' ? 'envLive' : env === 'testnet' ? 'envTestnet' : 'riskPaper'
    return h(
      'details',
      {
        id: 'bybit-quant-risk',
        className: 'bq-card bq-risk',
        onToggle: (event: React.SyntheticEvent<HTMLDetailsElement>) => setOpen(event.currentTarget.open),
      },
      h('summary', { className: 'bq-instrument-title' }, t('riskTitle')),
      h(
        'div',
        { className: 'bq-research-form' },
        data === null ? null : h('strong', null, t(environmentLabel)),
        h(
          'button',
          { type: 'button', className: 'bq-button', onClick: () => refreshNow((value) => value + 1) },
          t('riskRefresh'),
        ),
      ),
      data === null
        ? h('p', { role: 'status', className: 'bq-meta-label' }, t(view === null ? 'loading' : 'riskUnavailable'))
        : h(
            'div',
            null,
            data.controlConfigured
              ? h(
                  'div',
                  null,
                  h(
                    'button',
                    {
                      className: 'bq-button',
                      type: 'button',
                      onClick: () => {
                        if (prepareEmergency?.(data.environment) !== true)
                          setDraftFallback(emergencyDraft(data.environment))
                      },
                    },
                    t('riskApprovalButton'),
                  ),
                  h('p', { className: 'bq-meta-label' }, t('riskApprovalHint')),
                  draftFallback === null
                    ? null
                    : h('p', { role: 'status' }, t('riskDraftUnavailable'), ' ', h('code', null, draftFallback)),
                )
              : h('p', { className: 'bq-meta-label' }, t('riskControlDisabled')),
            data.native !== null
              ? observed(data.native, t)
              : h('p', { className: 'bq-meta-label' }, t('riskUnavailable')),
            h(
              'div',
              { className: 'bq-account-table' },
              h('h3', null, t('riskSimulated')),
              facts(
                [
                  ['riskMaxPosition', `${data.simulated.maxPositionPct}%`],
                  ['riskMaxDailyLoss', `${data.simulated.maxDailyLossPct}%`],
                  ['riskMaxDrawdown', `${data.simulated.maxDrawdownPct}%`],
                ],
                t,
              ),
            ),
          ),
    )
  }
}
