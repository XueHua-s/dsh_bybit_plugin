import type { components, paths } from './generated/testnet-paths.js'

export type TestnetStrategyPerformance = components['schemas']['TestnetStrategyPerformance']
export type TestnetPerformanceQuery = paths['/api/v1/testnet/strategy-performance']['get']['parameters']['query']
export const TESTNET_PERFORMANCE_DAY_MS = 86_400_000

export function testnetPerformanceParams(query: TestnetPerformanceQuery): URLSearchParams | null {
  const { symbol, start_ms, end_ms } = query
  const openedSince = query.opened_since_ms ?? start_ms
  if (
    !/^[A-Z0-9]{1,24}USDT$/u.test(symbol) ||
    !Number.isSafeInteger(start_ms) ||
    !Number.isSafeInteger(end_ms) ||
    !Number.isSafeInteger(openedSince) ||
    openedSince <= 0 ||
    openedSince > start_ms ||
    start_ms - openedSince > TESTNET_PERFORMANCE_DAY_MS ||
    end_ms > 9_222_767_236_854 ||
    end_ms <= start_ms ||
    end_ms - start_ms > TESTNET_PERFORMANCE_DAY_MS
  )
    return null
  const params = new URLSearchParams({ symbol, start_ms: String(start_ms), end_ms: String(end_ms) })
  if (query.opened_since_ms != null) params.set('opened_since_ms', String(openedSince))
  return params
}

export function matchesTestnetPerformance(data: TestnetStrategyPerformance, query: TestnetPerformanceQuery): boolean {
  const span = query.end_ms - query.start_ms
  if (
    data.symbol !== query.symbol ||
    data.start_ms !== query.start_ms ||
    data.end_ms !== query.end_ms ||
    (data.opened_since_ms ?? null) !== (query.opened_since_ms ?? null) ||
    data.covered_ms > span ||
    (data.gap_count === 0) !== (data.covered_ms === span)
  )
    return false
  const openingStart = query.opened_since_ms ?? query.start_ms
  let previousClose = openingStart
  for (const position of data.closed_positions) {
    if (
      position.opened_at_ms <= openingStart ||
      position.opened_at_ms < previousClose ||
      position.closed_at_ms < position.opened_at_ms ||
      position.closed_at_ms <= query.start_ms ||
      position.closed_at_ms > query.end_ms ||
      position.first_revision >= position.confirmed_revision ||
      (position.sampled_drawdown_usdt === null) !== (position.mark_samples === 0)
    )
      return false
    previousClose = position.closed_at_ms
  }
  return true
}
