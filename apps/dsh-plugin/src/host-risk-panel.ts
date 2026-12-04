import type { HostRuntime } from './host-runtime.js'
import { RISK_PANEL_PATH, type RiskDashboard, type RiskEnvironment } from './risk-panel-contract.js'

export function registerRiskPanel({ ctx, settings, demo, testnet, mainnet, paper }: HostRuntime): void {
  const accountEnvironment: RiskEnvironment =
    settings.env === 'live'
      ? 'mainnet'
      : settings.env === 'testnet'
        ? 'testnet'
        : settings.env === 'demo'
          ? 'demo'
          : 'internal_paper'
  ctx.inject(['webServer', 'connection'], (web) => {
    web.effect(
      () =>
        web.connection.fetch.register({
          path: RISK_PANEL_PATH,
          methods: ['GET'],
          requestBody: 'buffered',
          async fetch(request) {
            const headers = { 'cache-control': 'no-store' }
            const params = new URL(request.url).searchParams
            if (params.size !== 0 && (params.size !== 1 || params.get('environment') !== 'internal_paper'))
              return Response.json({ code: 'invalid_arguments' }, { status: 422, headers })
            // Paper is a deliberate separate ledger, never a fallback for an unavailable account.
            const environment = params.size === 0 ? accountEnvironment : 'internal_paper'
            const [demoRisk, demoStatus] =
              environment === 'demo' ? await Promise.all([demo.risk(request.signal), demo.status(request.signal)]) : []
            const entry = demoStatus?.ok === true ? (demoStatus.data.entry_control ?? null) : null
            const demoControl: RiskDashboard['demoControl'] =
              environment !== 'demo'
                ? null
                : {
                    state: !demo.controlConfigured
                      ? 'unconfigured'
                      : entry?.control_enabled === true
                        ? 'available'
                        : 'unknown',
                    entry,
                  }
            const controlConfigured =
              environment === 'demo'
                ? demoControl?.state === 'available'
                : environment === 'mainnet'
                  ? mainnet.control !== undefined
                  : environment === 'testnet'
                    ? testnet.controlConfigured
                    : paper.controlAvailability() === undefined
            const result =
              environment === 'mainnet'
                ? await mainnet.risk(request.signal)
                : environment === 'testnet'
                  ? await testnet.risk(request.signal)
                  : environment === 'demo'
                    ? demoRisk
                    : await paper.risk(request.signal)
            const data: RiskDashboard = {
              environment,
              accountEnvironment,
              controlConfigured,
              demoControl,
              native: result?.ok === true ? result.data : null,
              simulated: {
                maxPositionPct: settings.aiMaxPositionPct,
                maxDailyLossPct: settings.aiMaxDailyLossPct,
                maxDrawdownPct: settings.aiMaxDrawdownPct,
              },
            }
            return Response.json(data, { headers })
          },
        }),
      'bybit-quant: risk dashboard',
    )
  })
}
