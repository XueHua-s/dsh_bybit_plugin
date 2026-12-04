/** Synthetic GET-only Testnet envelopes for the normal smoke subprocess. Never delegates to a network. */
import { BybitClient, BybitError } from '../../dist/lib/bybit.js'

const scenarios = [
  'valid',
  'offline',
  'coded-offline',
  'application-error',
  'no-endpoint',
  'wrong-endpoint',
  'huge-code',
  'http-400',
  'http-401',
  'http-403',
  'http-404',
  'http-408',
  'http-429',
  'http-500',
  'http-502',
  'http-503',
  'http-504',
  'invalid-json',
  'missing-retcode',
  'string-retcode',
  'venue-error',
  'venue-with-http',
  'empty-ticker',
  'wrong-symbol',
  'zero-last',
  'bad-bars',
  'empty-instrument',
  'zero-step',
  'empty-book',
  'crossed-book',
  'empty-funding',
  'bad-funding-time',
  'wrong-funding-symbol',
] as const
export type PublicSmokeScenario = (typeof scenarios)[number]
const marker = 'SYNTHETIC_RESPONSE_MUST_NOT_BE_LOGGED'
const now = 1_700_000_000_000

export function parseScenario(value: string | undefined): PublicSmokeScenario {
  const scenario = scenarios.find((candidate) => candidate === value)
  if (scenario === undefined) throw new Error('unknown public smoke fixture')
  return scenario
}

/** Wire values deliberately exercise the actual client's conversion and validation path. */
export function publicResult(scenario: PublicSmokeScenario, path: string): Record<string, unknown> {
  switch (path) {
    case '/v5/market/tickers': {
      const ticker = {
        symbol: 'BTCUSDT',
        lastPrice: '100',
        prevPrice24h: '99',
        highPrice24h: '102',
        lowPrice24h: '98',
        volume24h: '20',
        turnover24h: '2000',
        bid1Price: '99',
        ask1Price: '101',
        ts: String(now),
      }
      if (scenario === 'wrong-symbol') ticker.symbol = 'ETHUSDT'
      if (scenario === 'zero-last') ticker.lastPrice = '0'
      return { list: scenario === 'empty-ticker' ? [] : [ticker] }
    }
    case '/v5/market/kline': {
      const bars = Array.from({ length: 50 }, (_, index) => [
        String(now - index * 3_600_000),
        '100',
        '102',
        '99',
        '101',
        '10',
      ])
      if (scenario === 'bad-bars') bars[0]![2] = '90'
      return { list: bars }
    }
    case '/v5/market/instruments-info': {
      const instrument = {
        symbol: 'BTCUSDT',
        status: 'Trading',
        baseCoin: 'BTC',
        quoteCoin: 'USDT',
        lotSizeFilter: { qtyStep: '0.001', minOrderQty: '0.001', minNotionalValue: '5' },
        priceFilter: { tickSize: '0.1' },
      }
      if (scenario === 'zero-step') instrument.lotSizeFilter.qtyStep = '0'
      return { list: scenario === 'empty-instrument' ? [] : [instrument] }
    }
    case '/v5/market/orderbook': {
      const book = {
        b: [
          ['99', '1'],
          ['98', '2'],
          ['97', '3'],
        ],
        a: [
          ['101', '1'],
          ['102', '2'],
          ['103', '3'],
        ],
        ts: now,
      }
      if (scenario === 'empty-book') book.a = []
      if (scenario === 'crossed-book') book.a[0]![0] = '98'
      return book
    }
    case '/v5/market/funding/history': {
      const records = [
        { symbol: 'BTCUSDT', fundingRate: '0', fundingRateTimestamp: String(now) },
        { symbol: 'BTCUSDT', fundingRate: '-0.0001', fundingRateTimestamp: String(now - 28_800_000) },
      ]
      if (scenario === 'bad-funding-time') records[0]!.fundingRateTimestamp = 'invalid'
      if (scenario === 'wrong-funding-symbol') records[0]!.symbol = 'ETHUSDT'
      return { list: scenario === 'empty-funding' ? [] : records }
    }
    default:
      throw new Error(marker)
  }
}

export async function syntheticPublicFetch(
  scenario: PublicSmokeScenario,
  input: Parameters<typeof fetch>[0],
  options?: Parameters<typeof fetch>[1],
): Promise<Response> {
  const url = new URL(input instanceof Request ? input.url : String(input))
  const headers = new Headers(options?.headers)
  if (url.origin !== 'https://api-testnet.bybit.com' || options?.method !== 'GET') throw new Error(marker)
  for (const name of headers.keys()) if (name.startsWith('x-bapi-')) throw new Error(marker)
  if (scenario === 'offline') throw new TypeError(marker)
  if (scenario === 'coded-offline') throw new TypeError(marker, { cause: { code: 'ENOTFOUND' } })
  if (scenario.startsWith('http-')) return new Response(marker, { status: Number(scenario.slice(5)) })
  if (scenario === 'invalid-json') return new Response(marker, { status: 200 })
  if (scenario === 'missing-retcode') return Response.json({ result: { list: [] }, retMsg: marker })
  if (scenario === 'string-retcode') return Response.json({ retCode: '0', result: { list: [] }, retMsg: marker })
  if (scenario === 'venue-error' || scenario === 'venue-with-http')
    return Response.json({ retCode: 10001, retMsg: marker }, { status: scenario === 'venue-with-http' ? 503 : 200 })
  return Response.json({ retCode: 0, retMsg: marker, result: publicResult(scenario, url.pathname) })
}

export function installPublicSmokeFixture(scenario: PublicSmokeScenario): void {
  if (scenario === 'application-error')
    BybitClient.prototype.ticker = async () => {
      throw new Error(marker)
    }
  if (scenario === 'no-endpoint')
    BybitClient.prototype.ticker = async () => {
      throw new BybitError(marker)
    }
  if (scenario === 'wrong-endpoint')
    BybitClient.prototype.ticker = async () => {
      throw new BybitError(marker, { endpoint: '/v5/account/wallet-balance' })
    }
  if (scenario === 'huge-code')
    BybitClient.prototype.ticker = async () => {
      throw new BybitError(marker, { endpoint: '/v5/market/tickers', status: 200, retCode: Number.MAX_SAFE_INTEGER })
    }
  globalThis.fetch = (input, options) => syntheticPublicFetch(scenario, input, options)
}

installPublicSmokeFixture(parseScenario(process.env.BQ_PUBLIC_SMOKE_CASE))
