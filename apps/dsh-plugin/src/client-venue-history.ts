import type * as React from 'react'
import type { VenueHistoryQuery, VenueHistoryView } from '@bybit-quant/quant-api-client'
import type { Translate } from './client-types.js'
import { VENUE_HISTORY_PANEL_PATH, type VenueHistoryPanelResponse } from './venue-history-panel-contract.ts'

const dayMs = 86_400_000
const dateAtUtc = (ms: number) => new Date(ms).toISOString().slice(0, 10)
const utcTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'short', timeStyle: 'medium', timeZone: 'UTC' })
type QueryPage = { query: VenueHistoryQuery; number: number }
type HistoryState =
  | 'initial'
  | 'loading'
  | 'venueDisabled'
  | 'venueUnavailable'
  | 'venueStartOver'
  | 'venueInvalidWindow'
  | VenueHistoryView

function utcDay(value: string): number | null {
  if (!/^\d{4}-\d{2}-\d{2}$/u.test(value)) return null
  const parsed = Date.parse(`${value}T00:00:00Z`)
  return Number.isFinite(parsed) && dateAtUtc(parsed) === value ? parsed : null
}

function newQuery(kind: VenueHistoryQuery['kind'], start: string, end: string, now: number): VenueHistoryQuery | null {
  const startMs = utcDay(start)
  const lastDay = utcDay(end)
  if (
    startMs === null ||
    lastDay === null ||
    startMs <= 0 ||
    lastDay > now ||
    lastDay < startMs ||
    lastDay - startMs > 6 * dayMs
  )
    return null
  const endMs = Math.min(lastDay + dayMs - 1, now)
  return endMs > startMs ? { kind, start_ms: startMs, end_ms: endMs } : null
}

export function venueHistoryPanel(react: Pick<typeof React, 'createElement' | 'useEffect' | 'useState'>) {
  const h = react.createElement
  return function VenueHistoryPanel({ environment, t }: { environment: 'demo' | 'testnet' | 'mainnet'; t: Translate }) {
    const [filters, setFilters] = react.useState(() => {
      const now = Date.now()
      return { kind: 'orders' as VenueHistoryQuery['kind'], start: dateAtUtc(now - 6 * dayMs), end: dateAtUtc(now) }
    })
    const [running, setRunning] = react.useState<QueryPage | null>(null)
    const [view, setView] = react.useState<HistoryState>('initial')
    function clear() {
      setRunning(null)
      setView('initial')
    }
    function start(page: QueryPage) {
      setView('loading')
      setRunning(page)
    }

    react.useEffect(() => {
      if (running === null) return
      const { query } = running
      const lifetime = new AbortController()
      const search = new URLSearchParams({
        kind: query.kind,
        start_ms: String(query.start_ms),
        end_ms: String(query.end_ms),
      })
      if (query.page != null) search.set('page', query.page)
      void (async () => {
        try {
          const response = await fetch(`${VENUE_HISTORY_PANEL_PATH}?${search}`, {
            credentials: 'same-origin',
            cache: 'no-store',
            redirect: 'error',
            headers: { accept: 'application/json' },
            signal: AbortSignal.any([lifetime.signal, AbortSignal.timeout(6_000)]),
          })
          if (response.status === 422) {
            if (!lifetime.signal.aborted) setView('venueStartOver')
            return
          }
          if (!response.ok) throw new Error('history_unavailable')
          const result = (await response.json()) as VenueHistoryPanelResponse
          if (lifetime.signal.aborted) return
          if (!result.ok) setView(result.code === 'disabled' ? 'venueDisabled' : 'venueUnavailable')
          else if (
            result.data.environment !== environment ||
            result.data.kind !== query.kind ||
            result.data.start_ms !== query.start_ms ||
            result.data.end_ms !== query.end_ms
          )
            setView('venueUnavailable')
          else setView(result.data)
        } catch {
          if (!lifetime.signal.aborted) setView('venueUnavailable')
        }
      })()
      return () => lifetime.abort()
    }, [running, environment])

    const data = typeof view === 'object' ? view : null
    const orders = data?.kind === 'orders'
    const headings = [
      'venueUtc',
      'exchangeOrderId',
      'colSymbol',
      'colSide',
      'colQty',
      'colPrice',
      ...(orders ? ['exchangeOrderState', 'mainnetExitQuantity'] : ['venueExecution', 'venueFee']),
    ]
    const results =
      data === null
        ? null
        : h(
            'div',
            null,
            h(
              'p',
              { role: 'status', className: 'bq-meta-label' },
              `${t('venuePage')} ${running?.number ?? 1} · ${utcTime.format(data.start_ms)} – ${utcTime.format(data.end_ms)} UTC`,
            ),
            data.rows.length === 0
              ? h('p', null, t('venueEmpty'))
              : h(
                  'div',
                  {
                    className: 'bq-account-scroll',
                    tabIndex: 0,
                    role: 'region',
                    'aria-label': t(orders ? 'venueOrders' : 'venueFills'),
                  },
                  h(
                    'table',
                    { className: 'bq-table', 'aria-label': t(orders ? 'venueOrders' : 'venueFills') },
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
                      data.rows.map((row) => {
                        const detail =
                          'trade_id' in row
                            ? [
                                h('code', { className: 'bq-account-id' }, row.trade_id),
                                [row.fee, row.fee_currency].filter((value) => value !== null).join(' ') || '—',
                              ]
                            : [t(`venueOrder${row.status}`), row.filled_quantity]
                        const cells = [
                          utcTime.format(row.time_ms),
                          h('code', { className: 'bq-account-id' }, row.order_id),
                          row.symbol,
                          t(row.side === 'Buy' ? 'sideBuy' : 'sideSell'),
                          row.quantity,
                          row.price ?? '—',
                          ...detail,
                        ]
                        return h(
                          'tr',
                          { key: `${row.order_id}:${'trade_id' in row ? row.trade_id : ''}` },
                          cells.map((value, index) => h('td', { key: headings[index] }, value)),
                        )
                      }),
                    ),
                  ),
                ),
            data.window_limit_reached ? h('p', { role: 'status' }, t('venueLimitReached')) : null,
            data.next_page === null || running === null
              ? null
              : h(
                  'button',
                  {
                    type: 'button',
                    className: 'bq-button',
                    onClick: () =>
                      start({ query: { ...running.query, page: data.next_page }, number: running.number + 1 }),
                  },
                  t('venueNext'),
                ),
          )
    return h(
      'details',
      {
        className: 'bq-account-table bq-venue-history',
        onToggle: (event: React.SyntheticEvent<HTMLDetailsElement>) => {
          if (!event.currentTarget.open) clear()
        },
      },
      h('summary', { className: 'bq-instrument-title' }, t('venueHistory')),
      h(
        'form',
        {
          className: 'bq-research-form',
          onSubmit: (event: React.FormEvent) => {
            event.preventDefault()
            if (view === 'loading') return
            const query = newQuery(filters.kind, filters.start, filters.end, Date.now())
            if (query === null) {
              setRunning(null)
              setView('venueInvalidWindow')
            } else start({ query, number: 1 })
          },
        },
        h(
          'select',
          {
            value: filters.kind,
            'aria-label': t('venueHistory'),
            onChange: (event: React.ChangeEvent<HTMLSelectElement>) => {
              const kind = event.target.value === 'fills' ? 'fills' : 'orders'
              clear()
              setFilters((previous) => ({ ...previous, kind }))
            },
          },
          h('option', { value: 'orders' }, t('venueOrders')),
          h('option', { value: 'fills' }, t('venueFills')),
        ),
        ...(['start', 'end'] as const).map((field) =>
          h(
            'label',
            { key: field },
            t(field === 'start' ? 'venueFrom' : 'venueTo'),
            h('input', {
              type: 'date',
              required: true,
              value: filters[field],
              max: dateAtUtc(Date.now()),
              onChange: (event: React.ChangeEvent<HTMLInputElement>) => {
                const value = event.target.value
                clear()
                setFilters((previous) => ({ ...previous, [field]: value }))
              },
            }),
          ),
        ),
        h('button', { type: 'submit', className: 'bq-button', disabled: view === 'loading' }, t('venueSearch')),
      ),
      h('p', { className: 'bq-meta-label' }, t('venueSource')),
      typeof view === 'string' && view !== 'initial' ? h('p', { role: 'status' }, t(view)) : null,
      results,
    )
  }
}
