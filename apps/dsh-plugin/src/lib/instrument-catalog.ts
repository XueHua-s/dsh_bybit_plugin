import { INSTRUMENT_PAGE_SIZE, type InstrumentRow } from '../instrument-panel-contract.js'
import type { Category } from './bybit-types.js'
import type { createBybitMarketReads } from './bybit-read-market.js'

type PublicReads = Pick<ReturnType<typeof createBybitMarketReads>, 'instruments'>
type Snapshot = { rows: Map<string, InstrumentRow>; observedAt: number }
const MAX_VENUE_PAGES = 12
const VENUE_PAGE_SIZE = 500
const SPOT_LIMIT = 3000
const CACHE_MS = 60_000

/** Browse and verify against complete public category snapshots, independent of AI discovery. */
export function createInstrumentCatalogue(read: PublicReads) {
  const cached = new Map<Category, Snapshot>()
  const refreshing = new Map<Category, Promise<Snapshot>>()
  const lifetime = new AbortController()

  async function capture(category: Category): Promise<Snapshot> {
    const signal = AbortSignal.any([lifetime.signal, AbortSignal.timeout(8_000)])
    const rows = new Map<string, InstrumentRow>()
    const symbols = new Set<string>()
    const cursors = new Set<string>()
    let cursor: string | undefined
    for (let page = 0; page < MAX_VENUE_PAGES; page += 1) {
      const limit = category === 'spot' ? SPOT_LIMIT : VENUE_PAGE_SIZE
      const result = await read.instruments({ category, limit, cursor }, signal)
      if (result.truncated) throw new Error('catalogue_truncated')
      for (const row of result.instruments) {
        if (symbols.has(row.symbol)) throw new Error('catalogue_duplicate_symbol')
        symbols.add(row.symbol)
        if (category === 'spot' || (row.quoteCoin === 'USDT' && row.contractType === 'LinearPerpetual')) {
          rows.set(row.symbol, row)
        }
      }
      if (result.nextCursor === null) {
        signal.throwIfAborted()
        return { rows, observedAt: Date.now() }
      }
      if (cursors.has(result.nextCursor)) throw new Error('catalogue_cursor_cycle')
      cursors.add(result.nextCursor)
      cursor = result.nextCursor
    }
    throw new Error('catalogue_page_limit')
  }

  async function snapshot(category: Category): Promise<Snapshot> {
    lifetime.signal.throwIfAborted()
    const current = cached.get(category)
    const age = current === undefined ? Infinity : Date.now() - current.observedAt
    if (current !== undefined && age >= 0 && age < CACHE_MS) return current
    const pending = refreshing.get(category)
    if (pending !== undefined) return pending
    const update = capture(category)
      .then((value) => {
        cached.set(category, value)
        return value
      })
      .finally(() => refreshing.delete(category))
    refreshing.set(category, update)
    return update
  }

  return {
    async browse(category: Category, search: string, page: number) {
      const current = await snapshot(category)
      const matching = [...current.rows.values()]
        .filter((row) => `${row.symbol} ${row.baseCoin}/${row.quoteCoin}`.includes(search))
        .sort((left, right) => left.symbol.localeCompare(right.symbol, 'en'))
      const offset = page * INSTRUMENT_PAGE_SIZE
      return {
        total: matching.length,
        rows: matching.slice(offset, offset + INSTRUMENT_PAGE_SIZE),
        observedAt: current.observedAt,
      }
    },
    async canWatch(category: Category, symbols: readonly string[]): Promise<boolean> {
      if (symbols.length === 0) return true
      const { rows } = await snapshot(category)
      return symbols.every((symbol) => rows.get(symbol)?.status === 'Trading')
    },
    close() {
      lifetime.abort()
      cached.clear()
    },
  }
}
