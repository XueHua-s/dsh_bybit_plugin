import type { HostRuntime } from './host-runtime.js'
import { RISK_PANEL_PATH, type RiskDashboard, type RiskEnvironment } from './risk-panel-contract.js'

export function registerRiskPanel({ ctx, settings, testnet, mainnet, paper }: HostRuntime): void {
  const environment: RiskEnvironment =
    settings.env === 'live' ? 'mainnet' : settings.env === 'testnet' ? 'testnet' : 'internal_paper'
  ctx.inject(['webServer', 'connection'], (web) => {
    web.effect(
      () =>
        web.connection.fetch.register({
          path: RISK_PANEL_PATH,
          methods: ['GET'],
          requestBody: 'buffered',
          async fetch(request) {
            const headers = { 'cache-control': 'no-store' }
            if (new URL(request.url).searchParams.size !== 0)
              return Response.json({ code: 'invalid_arguments' }, { status: 422, headers })
            const controlConfigured =
              environment === 'mainnet'
                ? mainnet.control !== undefined
                : environment === 'testnet'
                  ? testnet.controlConfigured
                  : paper.controlAvailability() === undefined
            const result =
              environment === 'mainnet'
                ? await mainnet.risk(request.signal)
                : environment === 'testnet'
                  ? await testnet.risk(request.signal)
                  : await paper.risk(request.signal)
            const data: RiskDashboard = {
              environment,
              controlConfigured,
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
