import { createTrack, openPosition, recordDecision, riskGate } from '../../dist/lib/ai.js'
import { initialState } from '../../dist/lib/state.js'

export const symbol = 'LINKUSDT'
const price = 14

export const suggested = {
  symbol,
  action: 'long',
  sizePct: 5,
  stopPct: 2,
  takePct: 4,
  confidence: 0.7,
  horizonHours: 12,
  thesis: 'Closed candles confirm a sustained upward trend.',
  invalidation: 'A close below the support band.',
} as const

export function initialBook(closeExisting: boolean) {
  const state = initialState(10_000)
  if (!closeExisting) return state
  const now = Date.now()
  const track = createTrack(10_000, now)
  const decision = { ...suggested, stopPct: 20, takePct: 0, horizonHours: 48 }
  const riskConfig = {
    aiRiskPerTradePct: 1,
    aiMaxPositionPct: 20,
    aiMaxOpenPositions: 2,
    aiMaxDailyLossPct: 3,
    aiMaxDrawdownPct: 10,
  }
  const gate = riskGate({ decision, track, price, cfg: riskConfig })
  const entry = recordDecision(track, decision, { price, now, briefHash: 'fixture', context: {}, gate, status: 'open' })
  openPosition({ track, decision: entry, price, now })
  return { ...state, ai: track }
}

export function marketResponse(request: Request, trial: string): Response {
  if (request.method !== 'GET' || request.headers.has('authorization') || request.headers.has('x-bapi-api-key')) {
    throw new Error('fixture_market_read_only')
  }
  const url = new URL(request.url)
  if (url.searchParams.get('category') !== 'linear') throw new Error('fixture_market_not_linear')
  const selected = url.searchParams.get('symbol')
  if (selected !== null && selected !== symbol)
    return Response.json({ retCode: 10001, retMsg: 'Unknown fixture symbol' })
  const recent = Date.now()
  const dayChange = trial === 'flat' ? '14.8' : '13.2'
  const rows = {
    '/v5/market/instruments-info': {
      nextPageCursor: '',
      list: [
        {
          symbol,
          baseCoin: 'LINK',
          quoteCoin: 'USDT',
          status: trial === 'empty' ? 'Settling' : 'Trading',
          contractType: 'LinearPerpetual',
          lotSizeFilter: { qtyStep: '0.01', minOrderQty: '0.01', minNotionalValue: '5' },
          priceFilter: { tickSize: '0.001' },
        },
      ],
    },
    '/v5/market/tickers': {
      list: [
        {
          symbol,
          lastPrice: '14',
          prevPrice24h: dayChange,
          highPrice24h: '15',
          lowPrice24h: '13',
          volume24h: '12345678',
          turnover24h: '120000000',
          bid1Price: '13.997',
          ask1Price: '14.003',
          fundingRate: '0.00001',
          openInterest: '7000000',
        },
      ],
    },
    '/v5/market/orderbook': {
      b: [['13.997', trial === 'flat' ? '700' : '5000']],
      a: [['14.003', trial === 'flat' ? '5000' : '700']],
      ts: recent,
    },
    '/v5/market/funding/history': {
      list: [{ symbol, fundingRate: '0.00001', fundingRateTimestamp: String(recent - 60_000) }],
    },
    '/v5/market/kline': { list: candles(url, trial, recent) },
  }
  if (trial === 'unavailable' && url.pathname === '/v5/market/tickers') {
    return Response.json({ retCode: 10001, retMsg: 'Fixture discovery unavailable' })
  }
  if (!Object.hasOwn(rows, url.pathname)) throw new Error('fixture_market_path_forbidden')
  return Response.json({ retCode: 0, result: rows[url.pathname as keyof typeof rows] })
}

function candles(url: URL, trial: string, now: number): string[][] {
  const interval = Number(url.searchParams.get('interval') ?? 60)
  const step = (Number.isFinite(interval) ? interval : 60) * 60_000
  const currentBar = Math.floor(now / step) * step
  return Array.from({ length: trial === 'insufficient' || trial === 'guard-evidence' ? 5 : 120 }, (_, index) => {
    const shift = index * (trial === 'flat' ? 0.027 : -0.027)
    const close = price + shift
    return [currentBar - (index + 1) * step, close - 0.02, close + 0.05, close - 0.05, close, 100_000].map(String)
  })
}
