import assert from 'node:assert/strict'
import { rmSync } from 'node:fs'
import { instrument, ticker } from './legacy-market-tool-fixture.ts'

/** An exchange-shaped public catalogue shared by discovery, simulation and the dashboard. */
export function installIntegrationMarket(directory: string): () => void {
  const previous = globalThis.fetch
  const previousHome = process.env.DSH_HOME
  process.env.DSH_HOME = directory
  const cleanup = () => {
    globalThis.fetch = previous
    if (previousHome === undefined) delete process.env.DSH_HOME
    else process.env.DSH_HOME = previousHome
    rmSync(directory, { recursive: true, force: true })
  }
  process.once('exit', cleanup)
  const required = ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'XRPUSDT', 'AAPLUSDT', 'ETHUSDC', 'TSLAXUSDT']
  const symbols = [...required, ...Array.from({ length: 101 }, (_, index) => `FIX${index}USDT`)]
  const source = new Set(['https://api.bybit.com', 'https://api-testnet.bybit.com', 'https://api-demo.bybit.com'])
  const unexpected = new Set<string>()
  const now = Date.now()
  function price(symbol: string): number {
    if (symbol === 'BTCUSDT') return 60_000
    if (symbol.startsWith('ETH')) return 2_000
    return 100
  }
  globalThis.fetch = async (input, options) => {
    const request = new Request(input, options)
    const url = new URL(request.url)
    if (!source.has(url.origin) || request.method !== 'GET' || request.headers.has('X-BAPI-SIGN')) {
      unexpected.add('unregistered origin, method or signed request')
      throw new Error('unexpected integration request')
    }
    const symbol = url.searchParams.get('symbol') ?? 'BTCUSDT'
    const category = url.searchParams.get('category') ?? 'linear'
    const listed = url.searchParams.has('symbol') ? symbols.filter((item) => item === symbol) : symbols
    let result: unknown
    switch (url.pathname) {
      case '/v5/market/instruments-info':
        result = { category, list: listed.map((item) => instrument(item, category)), nextPageCursor: '' }
        break
      case '/v5/market/tickers':
        result = {
          category,
          list: listed.map((item) => ({
            ...ticker(item),
            lastPrice: String(price(item)),
            bid1Price: String(price(item) * 0.9999),
            ask1Price: String(price(item) * 1.0001),
            highPrice24h: String(price(item) * 1.02),
            lowPrice24h: String(price(item) * 0.98),
            fundingRate: '0.0001',
            openInterest: '12000',
          })),
        }
        break
      case '/v5/market/kline': {
        const interval = url.searchParams.get('interval') ?? '60'
        const width = (interval === 'D' ? 1440 : Number(interval)) * 60_000
        assert.ok(Number.isFinite(width) && width > 0)
        const count = Number(url.searchParams.get('limit') ?? 200)
        const end = Math.floor(now / width) * width
        result = {
          category,
          symbol,
          list: Array.from({ length: count }, (_, offset) => {
            const mid = price(symbol) * (1 + 0.025 * Math.sin(offset / 14))
            return [
              String(end - (offset + 1) * width),
              String(mid),
              String(mid * 1.002),
              String(mid * 0.998),
              String(mid),
              '15',
              String(15 * mid),
            ]
          }),
        }
        break
      }
      case '/v5/market/orderbook':
        result = {
          s: symbol,
          ts: now,
          b: [[String(price(symbol) * 0.9999), '6']],
          a: [[String(price(symbol) * 1.0001), '5']],
        }
        break
      case '/v5/market/funding/history':
        result = { category, list: [{ symbol, fundingRate: '0.0001', fundingRateTimestamp: String(now) }] }
        break
      default:
        unexpected.add(url.pathname)
        throw new Error('unregistered integration route')
    }
    return Response.json({ retCode: 0, retMsg: 'OK', time: now, result })
  }
  return () => {
    process.off('exit', cleanup)
    cleanup()
    assert.deepEqual([...unexpected], [])
  }
}
