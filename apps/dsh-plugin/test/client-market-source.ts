import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { marketSourceRow } from '../src/client-market-source.ts'
import { en, zh } from '../src/client-assets.ts'
import type { PanelPayload } from '../src/client-types.ts'

const require = createRequire(import.meta.url)
const React = require('react') as typeof import('react')
const { renderToStaticMarkup } = require('react-dom/server') as { renderToStaticMarkup(value: unknown): string }
const Source = marketSourceRow(React)
const base: PanelPayload = {
  ok: true,
  env: 'testnet',
  marketSource: 'bybit_public_mainnet',
  ticker: { last: 100, change24hPct: 0, high24h: 101, low24h: 99, turnover24h: 10 },
}
const scenarios = [
  { data: base, source: 'marketSourceMainnet', status: 'marketObserved' },
  {
    data: { ...base, env: 'live', marketSource: 'bybit_public_testnet' },
    source: 'marketSourceTestnet',
    status: 'marketObserved',
  },
  { data: { ...base, marketSource: 'bybit_public_demo' }, source: 'marketSourceDemo', status: 'marketObserved' },
  { data: { ...base, marketSource: 'unknown' }, source: 'marketSourceUnknown', status: 'marketObserved' },
  { data: { ...base, marketSource: undefined }, source: 'marketSourceUnknown', status: 'marketObserved' },
  {
    data: { ...base, marketSource: 'https://custom.invalid/?synthetic_private_context=1' },
    source: 'marketSourceUnknown',
    status: 'marketObserved',
  },
  { data: { ...base, marketSource: {} }, source: 'marketSourceUnknown', status: 'marketObserved' },
  { data: { ...base, marketSource: '__proto__' }, source: 'marketSourceUnknown', status: 'marketObserved' },
  { data: { ...base, cached: true }, source: 'marketSourceMainnet', status: 'marketCached' },
  { data: base, loading: true, source: 'marketSourceMainnet', status: 'marketRefreshing' },
  { data: { ...base, ok: false }, source: 'marketSourceUnknown', status: 'snapshotUnavailable' },
  { data: { ...base, ticker: undefined }, source: 'marketSourceUnknown', status: 'snapshotUnavailable' },
  { data: null, loading: true, source: 'marketSourceUnknown', status: 'loading' },
  { data: null, source: 'marketSourceUnknown', status: 'snapshotUnavailable' },
]
for (const language of [en, zh]) {
  const t = (key: string) => language[key as keyof typeof language] ?? key
  for (const scenario of scenarios) {
    // Decode as at the existing HTTP JSON boundary, including deliberately malformed source values.
    const data = JSON.parse(JSON.stringify(scenario.data)) as PanelPayload | null
    const html = renderToStaticMarkup(React.createElement(Source, { data, loading: scenario.loading ?? false, t }))
    assert.ok(html.includes(t('marketDataSource')))
    assert.ok(html.includes(t(scenario.source)))
    assert.ok(html.includes(t(scenario.status)))
    assert.doesNotMatch(html, /https?:|custom\.invalid|synthetic_private_context|__proto__/u)
  }
}
console.log(
  'ok bilingual market source: 28 fresh/cache/loading/failure/old-Host/unknown-wire cases; no raw URL or trading-env inference',
)
