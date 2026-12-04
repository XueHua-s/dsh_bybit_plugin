import type * as React from 'react'
import type { PanelPayload, Translate } from './client-types.js'
import type { PublicMarketSource } from './lib/public-market-source.js'

const labels: Record<PublicMarketSource, string> = {
  bybit_public_mainnet: 'marketSourceMainnet',
  bybit_public_testnet: 'marketSourceTestnet',
  bybit_public_demo: 'marketSourceDemo',
  unknown: 'marketSourceUnknown',
}

/** Quote provenance belongs to the selected snapshot, independently of persistent Profile facts. */
export function marketSourceRow(react: Pick<typeof React, 'createElement'>) {
  const h = react.createElement
  return function MarketSource({ data, loading, t }: { data: PanelPayload | null; loading: boolean; t: Translate }) {
    const observed =
      data?.ok === true &&
      typeof data.ticker?.last === 'number' &&
      Number.isFinite(data.ticker.last) &&
      data.ticker.last > 0
    const source = observed ? data.marketSource : undefined
    const label = typeof source === 'string' && Object.hasOwn(labels, source) ? labels[source] : labels.unknown
    const status = loading
      ? observed
        ? 'marketRefreshing'
        : 'loading'
      : observed
        ? data.cached === true
          ? 'marketCached'
          : 'marketObserved'
        : 'snapshotUnavailable'
    return h(
      'p',
      { className: 'bq-market-source', 'aria-label': t('marketDataSource') },
      h('span', { className: 'bq-meta-label' }, t('marketDataSource'), ' · '),
      h('strong', null, t(label)),
      ' · ',
      h('span', { className: 'bq-meta-label' }, t(status)),
    )
  }
}
