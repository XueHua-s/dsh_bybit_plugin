import { MARKET_ENDPOINTS } from './bybit-constants.js'

export type PublicMarketSource = 'bybit_public_mainnet' | 'bybit_public_testnet' | 'bybit_public_demo' | 'unknown'

/** Classify the actual public client base; never expose a custom URL or infer it from trading env. */
export function publicMarketSource(base: unknown): PublicMarketSource {
  if (typeof base !== 'string') return 'unknown'
  try {
    const url = new URL(base)
    if (url.href !== `${url.origin}/`) return 'unknown'
    switch (url.origin) {
      case MARKET_ENDPOINTS.live:
        return 'bybit_public_mainnet'
      case MARKET_ENDPOINTS.testnet:
        return 'bybit_public_testnet'
      case MARKET_ENDPOINTS.demo:
        return 'bybit_public_demo'
      default:
        return 'unknown'
    }
  } catch {
    return 'unknown'
  }
}
