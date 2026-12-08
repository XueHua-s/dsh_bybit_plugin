import type { Category, Env } from './lib/bybit-types.js'
import type { createBybitMarketReads } from './lib/bybit-read-market.js'

export const WATCHLIST_LIMIT = 24
export const INSTRUMENT_PAGE_SIZE = 24
export const CATALOGUE_PATH = '/api/bybit-quant/instruments'
export const WATCHLIST_PATH = '/api/bybit-quant/instruments/watchlist'
export const WATCHLIST_SAVE_PATH = `${WATCHLIST_PATH}/save`

export type WatchedInstrument = { category: Category; symbol: string }
export type Watchlist = { entries: WatchedInstrument[]; revision: string }
export type InstrumentRow = Awaited<
  ReturnType<ReturnType<typeof createBybitMarketReads>['instruments']>
>['instruments'][number]
export type InstrumentPage = {
  ok: true
  environment: Env
  dataEnvironment: 'testnet' | 'live'
  category: Category
  observedAt: number
  rows: InstrumentRow[]
  total: number
}
export type WatchlistResponse = Watchlist & { ok: true; environment: Env }

export function instrumentKey({ category, symbol }: WatchedInstrument): string {
  return `${category}:${symbol}`
}
