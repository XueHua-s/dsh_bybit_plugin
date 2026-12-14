import type * as React from 'react'
import type { Translate } from './client-types.js'
import {
  SETTINGS_PANEL_PATH,
  SETTINGS_PERMISSION_CHECK_TIMEOUT_MS,
  type DashboardSettings,
  type PermissionCheck,
} from './settings-panel-contract.ts'
import { bybitOAuthSettings } from './client-bybit-oauth.ts'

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

const bindingLabel = { bound: 'settingsIpBound', unbound: 'settingsIpUnbound', unknown: 'settingsUnknown' }
const permissionLabel = {
  reported: 'settingsScopeReported',
  not_reported: 'settingsScopeNotReported',
  unknown: 'settingsUnknown',
}
const testnetBalanceStatus = {
  positive: 'settingsTestnetFundsAvailable',
  non_positive: 'settingsTestnetFundsNeeded',
  unavailable: 'settingsTestnetFundsUnverified',
}

async function settingsData<T>(path: string, signal: AbortSignal, timeoutMs = 6_000): Promise<T> {
  const response = await fetch(path, {
    credentials: 'same-origin',
    cache: 'no-store',
    redirect: 'error',
    headers: { accept: 'application/json' },
    signal: AbortSignal.any([signal, AbortSignal.timeout(timeoutMs)]),
  })
  if (!response.ok) throw new Error('settings_unavailable')
  return (await response.json()) as T
}

export function settingsPanel(react: Pick<typeof React, 'createElement' | 'useState' | 'useEffect'>) {
  const h = react.createElement
  const OAuthSettings = bybitOAuthSettings(react)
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
      if (!open || environment === undefined || (environment !== 'testnet' && check === 0)) return
      const controller = new AbortController()
      const timeout = environment === 'testnet' ? SETTINGS_PERMISSION_CHECK_TIMEOUT_MS + 1_000 : 6_000
      setPermission('checking')
      void settingsData<PermissionCheck>(`${SETTINGS_PANEL_PATH}?view=permissions`, controller.signal, timeout)
        .then((value) => {
          if (!controller.signal.aborted) setPermission(value.environment === environment ? value : 'unavailable')
        })
        .catch(() => {
          if (!controller.signal.aborted) setPermission('unavailable')
        })
      return () => controller.abort()
    }, [open, check, environment])

    function refreshPermissions() {
      setPermission('checking')
      setCheck((previous) => previous + 1)
    }

    function connection() {
      const verified = typeof permission === 'object' && permission?.status === 'verified' ? permission : null
      const testnet = environment === 'testnet' ? verified?.testnet : undefined
      const mainnetWalletScopeReported =
        environment === 'live' &&
        verified?.permissions.some((name) =>
          ['AccountTransfer', 'SubMemberTransfer', 'SubMemberTransferList', 'Withdraw'].includes(name),
        )
      const scopeNeedsUpdate =
        testnet !== undefined &&
        (verified?.access === 'read_only' ||
          testnet.orderPermission === 'not_reported' ||
          testnet.additionalPermissions === 'reported')
      const result =
        permission === 'checking'
          ? t(environment === 'testnet' ? 'settingsTestnetChecking' : 'settingsChecking')
          : permission === null
            ? null
            : verified !== null
              ? `${t('settingsCheckVerified')} · ${t(verified.access === 'read_only' ? 'settingsRead' : 'settingsReadWrite')}`
              : t(
                  typeof permission === 'object' && permission.status === 'credentials_unavailable'
                    ? 'settingsCredentialsMissing'
                    : 'settingsPermissionUnavailable',
                )
      return h(
        'section',
        { className: 'bq-account-table' },
        h('h3', null, t('settingsConnection')),
        environment === 'testnet' || environment === 'live'
          ? h(OAuthSettings, {
              key: environment,
              env: environment,
              t,
              onAuthorized: () => {
                if (environment === 'testnet') refreshPermissions()
                else {
                  setCheck(0)
                  setPermission(null)
                }
              },
            })
          : null,
        testnet === undefined && result !== null ? h('p', { role: 'status' }, result) : null,
        mainnetWalletScopeReported
          ? h(
              'div',
              null,
              h('p', { role: 'status' }, t('settingsMainnetWalletScope')),
              h(
                'a',
                {
                  href: 'https://www.bybit.com/en/help-center/article/Introduction-to-the-AI-Subaccount',
                  target: '_blank',
                  rel: 'noopener noreferrer',
                },
                t('settingsManageAiSubaccount'),
              ),
            )
          : null,
        testnet === undefined
          ? null
          : h(
              'p',
              { role: 'status' },
              t(testnetBalanceStatus[testnet.availableBalance] ?? 'settingsTestnetFundsUnverified'),
            ),
        scopeNeedsUpdate
          ? h('p', null, t('settingsTestnetScopeRequired'))
          : testnet?.additionalPermissions === 'unknown'
            ? h('p', null, t('settingsTestnetScopeUnverified'))
            : null,
        h(
          'button',
          {
            className: 'bq-button',
            type: 'button',
            disabled: permission === 'checking',
            onClick: refreshPermissions,
          },
          t(environment === 'testnet' ? 'settingsRecheck' : 'settingsCheck'),
        ),
        testnet
          ? h(
              'details',
              { className: 'bq-account-table' },
              h('summary', null, t('settingsPermissionDetails')),
              h('p', null, result),
              facts(
                [
                  ['settingsIpBinding', t(bindingLabel[testnet.ipBinding] ?? 'settingsUnknown')],
                  ['settingsOrderPermission', t(permissionLabel[testnet.orderPermission] ?? 'settingsUnknown')],
                  [
                    'settingsAdditionalPermissions',
                    t(permissionLabel[testnet.additionalPermissions] ?? 'settingsUnknown'),
                  ],
                ],
                t,
              ),
              h('p', null, verified?.permissions.join(' · ') || t('settingsNoPermissions')),
              h('p', { className: 'bq-meta-label' }, t('settingsGrantHint')),
              scopeNeedsUpdate
                ? h(
                    'a',
                    {
                      href: 'https://testnet.bybit.com/app/user/api-management',
                      target: '_blank',
                      rel: 'noopener noreferrer',
                    },
                    t('settingsManageBybitPermissions'),
                  )
                : null,
            )
          : verified !== null
            ? h(
                'div',
                null,
                h('p', null, verified.permissions.join(' · ') || t('settingsNoPermissions')),
                h('p', { className: 'bq-meta-label' }, t('settingsGrantHint')),
              )
            : null,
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
                    : settings.automation.mode === 'mainnet_owner_unavailable'
                      ? 'settingsMainnetUnavailable'
                      : settings.automation.mode === 'native_mainnet_proposals'
                        ? 'settingsNativeMainnet'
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
