import type * as React from 'react'
import type { Translate } from './client-types.js'
import { SETTINGS_PANEL_PATH, type DashboardSettings, type PermissionCheck } from './settings-panel-contract.ts'

const environmentLabel = { testnet: 'envTestnet', demo: 'envDemo', live: 'envLive', internal_paper: 'riskPaper' }
const loopLabel = {
  disabled: 'readinessLoopDisabled',
  not_configured: 'readinessLoopNotConfigured',
  environment_rejected: 'readinessLoopEnvironmentRejected',
  starting: 'readinessLoopStarting',
  running: 'settingsLoopRunning',
  idle: 'readinessLoopIdle',
  backoff: 'readinessLoopBackoff',
  blocked: 'readinessLoopBlocked',
  stopping: 'readinessLoopStopping',
}

async function settingsData<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(path, {
    credentials: 'same-origin',
    cache: 'no-store',
    redirect: 'error',
    headers: { accept: 'application/json' },
    signal: AbortSignal.any([signal, AbortSignal.timeout(6_000)]),
  })
  if (!response.ok) throw new Error('settings_unavailable')
  return (await response.json()) as T
}

export function settingsPanel(react: Pick<typeof React, 'createElement' | 'useState' | 'useEffect'>) {
  const h = react.createElement
  const facts = (rows: Array<[string, string | number]>, t: Translate) =>
    h(
      'div',
      { className: 'bq-kv bq-account-values' },
      rows.map(([label, value]) =>
        h(
          'div',
          { className: 'bq-kv-item', key: label },
          h('span', { className: 'bq-meta-label' }, t(label)),
          h('strong', null, value),
        ),
      ),
    )
  const link = (id: string, title: string) =>
    h(
      'a',
      {
        href: `#${id}`,
        onClick: () => {
          const details = document.getElementById(id)
          if (details instanceof HTMLDetailsElement) details.open = true
        },
      },
      title,
    )

  return function SettingsPanel({ t }: { t: Translate }) {
    const [open, setOpen] = react.useState(false)
    const [data, setData] = react.useState<DashboardSettings | 'unavailable' | null>(null)
    const [check, setCheck] = react.useState(0)
    const [permission, setPermission] = react.useState<PermissionCheck | 'checking' | 'unavailable' | null>(null)
    const settings = typeof data === 'object' ? data : null
    const environment = settings?.environment

    react.useEffect(() => {
      if (!open) return
      const controller = new AbortController()
      void settingsData<DashboardSettings>(SETTINGS_PANEL_PATH, controller.signal)
        .then((value) => {
          if (!controller.signal.aborted) setData(value)
        })
        .catch(() => {
          if (!controller.signal.aborted) setData('unavailable')
        })
      return () => controller.abort()
    }, [open])
    react.useEffect(() => {
      if (!open || check === 0 || environment === undefined) return
      const controller = new AbortController()
      void settingsData<PermissionCheck>(`${SETTINGS_PANEL_PATH}?view=permissions`, controller.signal)
        .then((value) => {
          if (!controller.signal.aborted) setPermission(value.environment === environment ? value : 'unavailable')
        })
        .catch(() => {
          if (!controller.signal.aborted) setPermission('unavailable')
        })
      return () => controller.abort()
    }, [open, check, environment])

    function connection() {
      const result =
        permission === 'checking'
          ? t('settingsChecking')
          : permission === null
            ? null
            : typeof permission === 'object' && permission.status === 'verified'
              ? `${t('settingsCheckVerified')} · ${t(permission.access === 'read_only' ? 'settingsRead' : 'settingsReadWrite')}`
              : t(
                  typeof permission === 'object' && permission.status === 'credentials_unavailable'
                    ? 'settingsCredentialsMissing'
                    : 'settingsPermissionUnavailable',
                )
      return h(
        'section',
        { className: 'bq-account-table' },
        h('h3', null, t('settingsConnection')),
        h(
          'button',
          {
            className: 'bq-button',
            type: 'button',
            disabled: permission === 'checking',
            onClick: () => {
              setPermission('checking')
              setCheck((previous) => previous + 1)
            },
          },
          t('settingsCheck'),
        ),
        result === null ? null : h('p', { role: 'status' }, result),
        typeof permission === 'object' && permission?.status === 'verified'
          ? h('p', null, permission.permissions.join(' · ') || t('settingsNoPermissions'))
          : null,
        h('p', { className: 'bq-meta-label' }, t('settingsGrantHint')),
      )
    }

    return h(
      'details',
      {
        className: 'bq-card bq-settings',
        onToggle: (event: React.SyntheticEvent<HTMLDetailsElement>) => {
          const visible = event.currentTarget.open
          setOpen(visible)
          if (!visible) {
            setCheck(0)
            setPermission(null)
            setData(null)
          }
        },
      },
      h('summary', { className: 'bq-instrument-title' }, t('settingsTitle')),
      !settings
        ? h('p', { role: 'status' }, t(data === 'unavailable' ? 'settingsUnavailable' : 'loading'))
        : h(
            'div',
            null,
            facts([['settingsEnvironment', t(environmentLabel[settings.environment])]], t),
            connection(),
            h(
              'section',
              { className: 'bq-account-table' },
              h('h3', null, t('settingsStrategy')),
              facts(
                [
                  ['settingsDefaultSymbol', settings.symbol],
                  ['settingsDefaultMarket', settings.category],
                  ['settingsWatchlist', settings.watchlist.join(' · ') || t('settingsWatchlistEmpty')],
                  ['settingsPeriods', settings.timeframes.join(' · ')],
                  ['settingsFee', `${settings.backtestFeeBps} bps`],
                ],
                t,
              ),
              link('bybit-quant-strategy', t('settingsStrategyDefaults')),
            ),
            h(
              'section',
              { className: 'bq-account-table' },
              h('h3', null, t('settingsRisk')),
              facts(
                [
                  ['settingsPreviewNotional', `${settings.risk.previewNotionalUsdt} USDT`],
                  ['settingsAiEnabled', t(settings.risk.aiEnabled ? 'settingsEnabled' : 'settingsDisabled')],
                  ['riskMaxPosition', `${settings.risk.maxPositionPct}%`],
                  ['settingsMaxOpen', settings.risk.maxOpenPositions],
                  ['settingsAiRisk', `${settings.risk.riskPerTradePct}%`],
                  ['riskMaxDailyLoss', `${settings.risk.maxDailyLossPct}%`],
                  ['riskMaxDrawdown', `${settings.risk.maxDrawdownPct}%`],
                ],
                t,
              ),
              link('bybit-quant-risk', t('settingsNativeRisk')),
            ),
            h(
              'section',
              { className: 'bq-account-table' },
              h('h3', null, t('settingsAutomation')),
              h(
                'strong',
                null,
                t(
                  !settings.automation.enabled
                    ? 'settingsConversation'
                    : settings.automation.mode === 'native_testnet_requests'
                      ? 'settingsNativeTestnet'
                      : 'settingsSimulated',
                ),
              ),
              settings.automation.enabled
                ? facts(
                    [
                      ['settingsActiveState', t(loopLabel[settings.automation.state])],
                      ['readinessLoopEnvironment', t(environmentLabel[settings.automation.environment])],
                      ['readinessLoopCadence', `${settings.automation.intervalMs / 60_000} ${t('settingsMinute')}`],
                    ],
                    t,
                  )
                : null,
            ),
          ),
    )
  }
}
