import type * as React from 'react'
import type { DemoTradingBook, MainnetTradingBook, TradingBook } from '@bybit-quant/quant-api-client'
import { observationHook, type ObservationView } from './client-observation.ts'
import { venueHistoryPanel } from './client-venue-history.ts'
import type { Translate } from './client-types.js'

type Exchange = 'demo' | 'mainnet' | 'testnet'
type Book = DemoTradingBook | MainnetTradingBook | TradingBook
type Observation = { ok: true; data: Book } | { ok: false; code: string }

const labels: Record<Exclude<ObservationView<Book>['phase'], 'observed'>, string> = {
  initial: 'exchangeBookInitial',
  checking: 'loading',
  disabled: 'exchangeBookDisabled',
  unavailable: 'exchangeBookUnavailable',
  stale: 'exchangeBookStale',
}
const orderLabels: Record<Book['orders'][number]['state'], string> = {
  open: 'exchangeOrderOpen',
  pending: 'exchangeOrderPending',
  partial: 'mainnetExitPartial',
  conditional: 'exchangeOrderConditional',
}
const maximumValuationAgeMs = 30_000
const maximumDisplayAgeMs = 15_000

function decodeBook(value: unknown, environment: Exchange, now: number) {
  // The same-origin Host already validates the full generated contract and owner session.
  const observed = value as Observation
  if (!observed.ok) {
    return { phase: observed.code === `${environment}_observation_disabled` ? 'disabled' : 'unavailable' } as const
  }
  const data = observed.data
  const valuedAt = data.valuation_time_ms
  if (
    data.environment !== environment ||
    data.source !== `${environment}_reconciliation` ||
    (data.environment === 'mainnet' && !data.reconciliation_complete) ||
    typeof valuedAt !== 'number' ||
    !Number.isSafeInteger(valuedAt) ||
    valuedAt > now + 1000
  ) {
    return { phase: 'unavailable' } as const
  }
  return {
    phase: 'observed',
    data,
    expiresAt: Math.min(valuedAt + maximumValuationAgeMs, now + maximumDisplayAgeMs),
  } as const
}

export function exchangeBookPanel(react: Pick<typeof React, 'createElement' | 'useState' | 'useEffect'>) {
  const h = react.createElement
  const useObservation = observationHook(react)
  const VenueHistory = venueHistoryPanel(react)

  return function ExchangeBookPanel({
    environment,
    t,
    configured,
  }: {
    environment: Exchange
    t: Translate
    configured?: boolean | undefined
  }) {
    const { state, check } = useObservation('trading-book', environment, decodeBook, 6_000)
    const data = state.phase === 'observed' ? state.data : null
    const label = t(environment === 'mainnet' ? 'envLive' : environment === 'testnet' ? 'envTestnet' : 'envDemo')
    const orderSide = (side: 'buy' | 'sell') => t(side === 'buy' ? 'sideBuy' : 'sideSell')
    const amount = (value: string | null | undefined, unit = '') => (value == null ? '—' : `${value}${unit}`)
    const id = (value: string) => h('code', { className: 'bq-account-id' }, value)
    const table = (
      title: string,
      headings: readonly string[],
      rows: readonly { key: string; cells: React.ReactNode[] }[],
      empty: string,
    ) =>
      h(
        'div',
        { className: 'bq-account-table' },
        h('h3', null, t(title)),
        rows.length === 0
          ? h('p', { className: 'bq-empty' }, t(empty))
          : h(
              'div',
              { className: 'bq-account-scroll', tabIndex: 0, role: 'region', 'aria-label': t(title) },
              h(
                'table',
                { className: 'bq-table', 'aria-label': t(title) },
                h(
                  'thead',
                  null,
                  h(
                    'tr',
                    null,
                    headings.map((key) => h('th', { key, scope: 'col' }, t(key))),
                  ),
                ),
                h(
                  'tbody',
                  null,
                  rows.map((row) =>
                    h(
                      'tr',
                      { key: row.key },
                      row.cells.map((value, index) => h('td', { key: headings[index] }, value)),
                    ),
                  ),
                ),
              ),
            ),
      )
    const summary =
      data === null
        ? null
        : ([
            ['exchangeTotalEquity', amount(data.account_equity_usd, ' USD')],
            ['exchangeWallet', amount(data.ledger_balance_usdt, ' USDT')],
            ['exchangeMargin', amount(data.available_usdt, ' USDT')],
            ['exchangeRealized', amount(data.realized_pnl_usdt, ' USDT')],
            ['exchangeUnrealized', amount(data.unrealized_pnl_usdt, ' USDT')],
          ] as const)
    return h(
      'section',
      { className: 'bq-card bq-account', 'aria-label': `${t('exchangeBookTitle')} · ${label}` },
      h(
        'div',
        { className: 'bq-account-head' },
        h('h2', { className: 'bq-card-title' }, t('exchangeBookTitle'), h('span', null, label)),
        h(
          'button',
          { type: 'button', className: 'bq-button', disabled: state.phase === 'checking', onClick: check },
          t('exchangeBookCheck'),
        ),
      ),
      h(
        'div',
        { role: 'status', className: 'bq-meta-label' },
        state.phase === 'observed'
          ? `${t('mainnetReconciled')} · ${t('updated')} ${new Date(state.data.valuation_time_ms ?? 0).toLocaleString()}`
          : t(labels[state.phase === 'initial' && configured === false ? 'disabled' : state.phase]),
      ),
      data?.protected ? h('p', { className: 'bq-meta-label' }, t('mainnetProtected')) : null,
      summary === null
        ? null
        : h(
            'div',
            { className: 'bq-kv bq-account-values' },
            summary.map(([key, value]) =>
              h(
                'div',
                { key, className: 'bq-kv-item' },
                h('span', { className: 'bq-meta-label' }, t(key)),
                h('strong', null, value),
              ),
            ),
          ),
      data === null
        ? null
        : table(
            'positions',
            ['colSymbol', 'colSide', 'colQty', 'colAvg', 'colMark', 'exchangeTakeProfit', 'exchangeStopLoss'],
            data.positions.map((row) => ({
              key: `${row.symbol}:${row.side}:${String(row.position_index)}`,
              cells: [
                row.symbol,
                t(row.side === 'buy' ? 'long' : 'exchangeShort'),
                row.quantity,
                amount(row.average_entry_price),
                amount(row.mark_price),
                amount(row.take_profit),
                amount(row.stop_loss),
              ],
            })),
            'noPositions',
          ),
      data === null
        ? null
        : table(
            'exchangeOpenOrders',
            [
              'exchangeOrderId',
              'colSymbol',
              'colSide',
              'exchangeOrderState',
              'colQty',
              'mainnetExitQuantity',
              'exchangeLimit',
            ],
            data.orders.map((row) => ({
              key: row.order_id,
              cells: [
                id(row.order_id),
                row.symbol,
                orderSide(row.side),
                [t(orderLabels[row.state]), row.reduce_only ? t('exchangeReduceOnly') : null]
                  .filter(Boolean)
                  .join(' · '),
                row.quantity,
                row.filled_quantity,
                amount(row.limit_price),
              ],
            })),
            'exchangeNoOrders',
          ),
      data === null
        ? null
        : table(
            'exchangeFills',
            ['colTime', 'exchangeOrderId', 'colSymbol', 'colSide', 'colQty', 'colPrice'],
            (data.recent_fills ?? []).map((row) => ({
              key: `${row.order_id}:${row.trade_id}`,
              cells: [
                new Date(row.filled_at_ms).toLocaleString(),
                id(row.order_id),
                row.symbol,
                orderSide(row.side),
                row.quantity,
                row.price,
              ],
            })),
            data.recent_fills == null ? 'exchangeFillUnavailable' : 'exchangeNoFills',
          ),
      h(VenueHistory, { environment, t }),
    )
  }
}
