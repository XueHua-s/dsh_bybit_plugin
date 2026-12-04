import { parseVenueHistoryQuery } from '@bybit-quant/quant-api-client'
import type { HostRuntime } from './host-runtime.js'
import { VENUE_HISTORY_PANEL_PATH, type VenueHistoryPanelResponse } from './venue-history-panel-contract.js'

export function registerVenueHistoryPanel({ ctx, settings, demo, testnet, mainnet }: HostRuntime): void {
  const read =
    settings.env === 'testnet'
      ? testnet.venueHistory
      : settings.env === 'live'
        ? mainnet.venueHistory
        : settings.env === 'demo'
          ? demo.venueHistory
          : undefined
  const json = (data: VenueHistoryPanelResponse, status = 200) =>
    Response.json(data, { status, headers: { 'cache-control': 'no-store' } })
  ctx.inject(['webServer', 'connection'], (web) => {
    web.effect(
      () =>
        web.connection.fetch.register({
          path: VENUE_HISTORY_PANEL_PATH,
          methods: ['GET'],
          requestBody: 'buffered',
          async fetch(request) {
            const query = parseVenueHistoryQuery(new URL(request.url).searchParams)
            if (query === null) return json({ ok: false, code: 'invalid_request' }, 422)
            if (read === undefined) return json({ ok: false, code: 'disabled' })
            const response = await read(query, request.signal)
            if (response.ok) return json({ ok: true, data: response.data })
            if (response.code === 'invalid_request') return json({ ok: false, code: 'invalid_request' }, 422)
            const disabled =
              response.code === 'testnet_observation_disabled' ||
              response.code === 'mainnet_observation_disabled' ||
              response.code === 'demo_observation_disabled'
            return json({ ok: false, code: disabled ? 'disabled' : 'unavailable' })
          },
        }),
      'bybit-quant: venue history',
    )
  })
}
