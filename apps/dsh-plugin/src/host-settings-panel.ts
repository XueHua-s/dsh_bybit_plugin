import type { HostRuntime } from './host-runtime.js'
import { BybitCredentialsUnavailable } from './lib/bybit-error.js'
import { assetPattern, InvalidBybitReadResponse } from './lib/bybit-read-wire.js'
import {
  SETTINGS_PANEL_PATH,
  SETTINGS_PERMISSION_CHECK_TIMEOUT_MS,
  type DashboardSettings,
  type PermissionCheck,
} from './settings-panel-contract.js'

export function registerSettingsPanel({
  ctx,
  settings,
  client,
  watchlist,
  aiScheduler,
  testnet,
  mainnet,
}: HostRuntime): void {
  const environment = settings.env
  const json = (data: DashboardSettings | PermissionCheck | { code: 'invalid_arguments' }, status = 200) =>
    Response.json(data, { status, headers: { 'cache-control': 'no-store' } })
  async function permissions(signal: AbortSignal): Promise<PermissionCheck> {
    try {
      const testnet = environment === 'testnet'
      const timeout = AbortSignal.timeout(testnet ? SETTINGS_PERMISSION_CHECK_TIMEOUT_MS : 5_000)
      const value = await client.accountReads.permissions(AbortSignal.any([signal, timeout]), testnet)
      return { environment, status: 'verified', ...value }
    } catch (error) {
      const status =
        error instanceof BybitCredentialsUnavailable
          ? 'credentials_unavailable'
          : error instanceof InvalidBybitReadResponse
            ? 'invalid_exchange_response'
            : 'unavailable'
      return { environment, status }
    }
  }

  ctx.inject(['webServer', 'connection'], (web) => {
    web.effect(
      () =>
        web.connection.fetch.register({
          path: SETTINGS_PANEL_PATH,
          methods: ['GET'],
          requestBody: 'buffered',
          async fetch(request) {
            const query = new URL(request.url).searchParams
            if (query.size === 1 && query.get('view') === 'permissions') return json(await permissions(request.signal))
            if (query.size !== 0) return json({ code: 'invalid_arguments' }, 422)
            const { state, enabled, intervalMs, environment: loopEnvironment } = aiScheduler.snapshot()
            const mode =
              environment === 'live' && loopEnvironment === 'live' && mainnet.proposalConfigured
                ? 'native_mainnet_proposals'
                : environment === 'testnet' && loopEnvironment === 'testnet' && testnet.proposalConfigured
                  ? 'native_testnet_requests'
                  : environment === 'live'
                    ? 'mainnet_owner_unavailable'
                    : 'simulated_decisions_only'
            return json({
              environment,
              symbol: settings.defaultSymbol,
              category: settings.defaultCategory,
              watchlist: watchlist()
                .filter((symbol) => assetPattern.test(symbol))
                .slice(0, 24),
              timeframes: settings.aiTimeframes,
              backtestFeeBps: settings.feeBps,
              risk: {
                previewNotionalUsdt: settings.maxOrderNotionalUsd,
                aiEnabled: settings.aiEnabled,
                maxPositionPct: settings.aiMaxPositionPct,
                maxOpenPositions: settings.aiMaxOpenPositions,
                riskPerTradePct: settings.aiRiskPerTradePct,
                maxDailyLossPct: settings.aiMaxDailyLossPct,
                maxDrawdownPct: settings.aiMaxDrawdownPct,
              },
              automation: { state, enabled, intervalMs, environment: loopEnvironment, mode },
            })
          },
        }),
      'bybit-quant: settings dashboard',
    )
  })
}
