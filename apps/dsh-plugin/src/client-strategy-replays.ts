import type * as React from 'react'
import type { StrategyRef, StrategyStudy } from '@bybit-quant/quant-api-client'
import type { Translate } from './client-types.js'

const isoLength = { minute: 16, second: 19, millisecond: 23 }
type ElementFactory = typeof React.createElement

export const pct = (value: number | null) => (value === null ? '—' : `${(100 * value).toFixed(2)}%`)
export const labelRef = (ref: StrategyRef) => `${ref.strategy_id} @ ${ref.version}`

export function datasetLabel(dataset: StrategyStudy['dataset']): string {
  const symbols =
    'kind' in dataset && dataset.kind === 'paired_candles'
      ? `${dataset.symbol} ↔ ${dataset.hedge_symbol}`
      : dataset.symbol
  return `${symbols} · ${dataset.dataset_version}`
}

export function timestamp(value: number, precision: keyof typeof isoLength = 'minute'): string {
  const date = new Date(value)
  return Number.isFinite(date.getTime()) ? date.toISOString().slice(0, isoLength[precision]).replace('T', ' ') : '—'
}

export function strategyTable(
  h: ElementFactory,
  title: string,
  headings: string[],
  rows: { key: string; values: React.ReactNode[] }[],
) {
  return h(
    'div',
    { className: 'bq-account-scroll' },
    h(
      'table',
      { className: 'bq-table', 'aria-label': title },
      h(
        'thead',
        null,
        h(
          'tr',
          null,
          headings.map((heading) => h('th', { key: heading, scope: 'col' }, heading)),
        ),
      ),
      h(
        'tbody',
        null,
        rows.map((row) =>
          h(
            'tr',
            { key: row.key },
            row.values.map((value, position) => h('td', { key: headings[position] }, value)),
          ),
        ),
      ),
    ),
  )
}

export function strategyReplays(h: ElementFactory, study: StrategyStudy, t: Translate) {
  const { dataset, replays } = study
  if (replays.length === 0) return h('p', { className: 'bq-empty' }, t('strategyUnavailable'))
  const pair = 'kind' in dataset && dataset.kind === 'paired_candles'
  const events = 'kind' in dataset && !pair
  const passive = 'kind' in dataset && dataset.kind === 'passive_tape'
  const precision = passive ? 'millisecond' : events ? 'second' : 'minute'
  const headings = [
    'strategyReportWindow',
    'strategyReportPeriod',
    passive ? 'strategyReportDepthSamples' : 'strategyReportSamples',
    'strategyReportNetReturn',
    'strategyReportDrawdown',
    'strategyReportFills',
    ...(pair
      ? [
          'strategyReportPairFit',
          'strategyReportCalibration',
          'strategyReportResidual',
          'strategyReportTerminalImbalance',
        ]
      : [passive ? 'strategyReportPartialOrders' : events ? 'strategyReportTail' : 'strategyReportSharpe']),
  ].map(t)
  return h(
    'div',
    null,
    replays.map((report) =>
      h(
        'section',
        { key: labelRef(report) },
        replays.length > 1 ? h('h4', null, labelRef(report)) : null,
        h('p', { className: 'bq-meta-label' }, `${datasetLabel(dataset)} · NautilusTrader ${report.engine_version}`),
        strategyTable(
          h,
          replays.length > 1 ? `${t('strategyReport')} · ${labelRef(report)}` : t('strategyReport'),
          headings,
          report.windows.map((window) => {
            const metrics = new Map(window.metrics.map(({ name, value }) => [name, value]))
            const number = (name: string) => {
              const value = metrics.get(name)
              return typeof value === 'number' ? value : null
            }
            return {
              key: window.artifact_sha256,
              values: [
                t(
                  events && window.phase === 'backtest'
                    ? 'strategyWindow_development'
                    : `strategyWindow_${window.phase}`,
                ),
                `${timestamp(window.start_ms, precision)} → ${timestamp(window.end_ms, precision)}`,
                window.samples,
                pct(number('net_return')),
                pct(number('max_drawdown')),
                number('filled_orders') ?? '—',
                ...(pair
                  ? [
                      t(metrics.get('pair_qualified') === true ? 'strategyPairQualified' : 'strategyPairAbstained'),
                      window.train_start_ms === null || window.train_end_ms === null
                        ? '—'
                        : `${timestamp(window.train_start_ms)} → ${timestamp(window.train_end_ms)}`,
                      number('peak_hedge_residual_usdt')?.toPrecision(4) ?? '—',
                      t(metrics.get('terminal_imbalance') === true ? 'strategyPairImbalanced' : 'strategyPairBalanced'),
                    ]
                  : [
                      passive
                        ? (number('partial_orders') ?? '—')
                        : events
                          ? pct(number('observation_expected_shortfall_95'))
                          : (number('hourly_sharpe_annualized')?.toFixed(2) ?? '—'),
                    ]),
              ],
            }
          }),
        ),
      ),
    ),
  )
}
