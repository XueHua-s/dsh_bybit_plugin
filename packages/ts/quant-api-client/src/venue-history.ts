import type { components, paths } from './generated/testnet-paths.js'

export type VenueHistoryQuery = paths['/api/v1/testnet/venue-history']['get']['parameters']['query']
export type VenueHistoryView = components['schemas']['VenueHistoryView']
export const VENUE_HISTORY_DAY_MS = 86_400_000
const pagePattern = /^[A-Za-z0-9_-]{32}$/u
const fields = ['kind', 'start_ms', 'end_ms', 'page']

function validQuery(query: VenueHistoryQuery): boolean {
  return (
    (query.kind === 'orders' || query.kind === 'fills') &&
    Number.isSafeInteger(query.start_ms) &&
    Number.isSafeInteger(query.end_ms) &&
    query.start_ms > 0 &&
    query.end_ms > query.start_ms &&
    query.end_ms - query.start_ms <= 7 * VENUE_HISTORY_DAY_MS &&
    (query.page == null || (typeof query.page === 'string' && pagePattern.test(query.page)))
  )
}

export function parseVenueHistoryQuery(params: URLSearchParams): VenueHistoryQuery | null {
  if ([...params.keys()].some((key) => !fields.includes(key) || params.getAll(key).length !== 1)) return null
  const kind = params.get('kind')
  const start = params.get('start_ms')
  const end = params.get('end_ms')
  if (
    (kind !== 'orders' && kind !== 'fills') ||
    start === null ||
    end === null ||
    !/^\d{1,16}$/u.test(start) ||
    !/^\d{1,16}$/u.test(end)
  )
    return null
  const query: VenueHistoryQuery = { kind, start_ms: Number(start), end_ms: Number(end), page: params.get('page') }
  return validQuery(query) ? query : null
}

export function venueHistoryParams(query: VenueHistoryQuery): URLSearchParams | null {
  if (!validQuery(query)) return null
  const params = new URLSearchParams({
    kind: query.kind,
    start_ms: String(query.start_ms),
    end_ms: String(query.end_ms),
  })
  if (query.page != null) params.set('page', query.page)
  return params
}

export function matchesVenueHistory(data: VenueHistoryView, query: VenueHistoryQuery): boolean {
  if (
    data.source !== 'bybit_history' ||
    data.kind !== query.kind ||
    data.start_ms !== query.start_ms ||
    data.end_ms !== query.end_ms ||
    (data.window_limit_reached && data.next_page !== null) ||
    (query.page != null && data.next_page === query.page)
  )
    return false
  const identifiers = new Set<string>()
  for (const row of data.rows) {
    if (row.time_ms < query.start_ms || row.time_ms > query.end_ms || 'trade_id' in row !== (query.kind === 'fills'))
      return false
    const key = JSON.stringify([row.order_id, 'trade_id' in row ? row.trade_id : null])
    if (identifiers.has(key)) return false
    identifiers.add(key)
  }
  return true
}
