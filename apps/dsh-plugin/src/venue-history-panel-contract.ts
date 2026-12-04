import type { VenueHistoryView } from '@bybit-quant/quant-api-client'

export const VENUE_HISTORY_PANEL_PATH = '/api/bybit-quant/venue-history'
export type VenueHistoryPanelResponse =
  | { ok: true; data: VenueHistoryView }
  | { ok: false; code: 'disabled' | 'invalid_request' | 'unavailable' }
