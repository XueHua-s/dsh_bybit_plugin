import assert from 'node:assert/strict'
import { BybitClient } from '../dist/lib/bybit.js'
import { publicMarketSource } from '../dist/lib/public-market-source.js'

let checks = 0
for (const env of ['testnet', 'demo', 'live'] as const) {
  for (const [base, expected] of [
    ['https://api.bybit.com', 'bybit_public_mainnet'],
    ['https://api-testnet.bybit.com', 'bybit_public_testnet'],
    ['https://api-demo.bybit.com', 'bybit_public_demo'],
  ] as const) {
    const client = new BybitClient({ env, marketEndpoint: base })
    assert.equal(publicMarketSource(client.marketBase), expected)
    assert.equal(publicMarketSource(base + '/'), expected)
    checks += 2
  }
}
for (const input of [
  undefined,
  null,
  1,
  {},
  [],
  '',
  'not a URL',
  'https://custom.invalid',
  'http://api.bybit.com',
  'https://api.bybit.com:8443',
  'https://api.bybit.com/private',
  'https://api.bybit.com?sample=synthetic-only',
  'https://api.bybit.com#fixture',
  'https://api.bybit.com?',
  'https://api.bybit.com#',
  'https://fixture@api.bybit.com',
  'https://api.bybit.com.custom.invalid',
  'https://api-testnet.bybit.com/path',
  'https://api-demo.bybit.com?synthetic=1',
]) {
  assert.equal(publicMarketSource(input), 'unknown')
  checks += 1
}
assert.equal(publicMarketSource('https://API.BYBIT.COM:443/'), 'bybit_public_mainnet')
checks += 1
console.log(
  `ok public market source: ${checks} classifier cases, actual client base independent of trading env, custom/ambiguous/missing values remain unknown`,
)
