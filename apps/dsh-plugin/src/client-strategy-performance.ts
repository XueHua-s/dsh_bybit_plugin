import type * as React from 'react'
import type { TestnetStrategyPerformance } from '@bybit-quant/quant-api-client'
import { labelRef, strategyTable, timestamp } from './client-strategy-replays.ts'
import type { Translate } from './client-types.js'
import { STRATEGY_CENTER_PATH, type StrategyPerformanceView } from './strategy-center-contract.ts'

type Runtime = Pick<typeof React, 'createElement' | 'useState' | 'useEffect'>
type Read = (path: string, signal: AbortSignal) => Promise<StrategyPerformanceView>
const DAY_MS = 86_400_000

export function strategyPerformancePanel(react: Runtime, read: Read) {
  const h = react.createElement

  function report(data: TestnetStrategyPerformance, t: Translate) {
    return h(
      'div',
      { 'aria-live': 'polite' },
      h('p', null, `${t('strategyPerformanceCoverage')} ${(data.covered_ms / 1000).toFixed(3)} / ${DAY_MS / 1000} s`),
      data.gap_count === 0 ? null : h('p', null, `${t('strategyPerformanceGaps')} ${data.gap_count}`),
      data.unattributed_closures === 0
        ? null
        : h('p', null, `${t('strategyPerformanceUnattributed')} ${data.unattributed_closures}`),
      data.ambiguous_movements === 0
        ? null
        : h('p', null, `${t('strategyPerformanceAmbiguous')} ${data.ambiguous_movements}`),
      data.open_position_seen ? h('p', null, t('strategyPerformanceOpen')) : null,
      data.read_limit_reached ? h('p', null, t('strategyPerformanceReadLimit')) : null,
      data.closed_positions_omitted === 0
        ? null
        : h('p', null, `${t('strategyPerformanceOmitted')} ${data.closed_positions_omitted}`),
      data.closed_positions.length === 0
        ? h('p', { className: 'bq-empty' }, t('strategyPerformanceEmpty'))
        : strategyTable(
            h,
            t('strategyPerformance'),
            [
              'strategyVersion',
              'strategyPerformanceClosed',
              'strategyExecutionSide',
              'strategyPerformanceGross',
              'strategyPerformanceFunding',
              'strategyExecutionFee',
              'strategyPerformanceNet',
              'strategyPerformanceDrawdown',
            ].map(t),
            data.closed_positions.map((position) => ({
              key: `${position.first_revision}:${position.opened_at_ms}:${position.closed_at_ms}`,
              values: [
                labelRef(position.strategy),
                timestamp(position.closed_at_ms),
                t(position.side === 'long' ? 'strategyPerformanceLong' : 'strategyPerformanceShort'),
                position.gross_pnl_usdt,
                position.funding_usdt,
                position.fees_usdt,
                position.net_pnl_usdt,
                position.sampled_drawdown_usdt === null
                  ? t('strategyExecutionUnknown')
                  : `${position.sampled_drawdown_usdt} (${position.mark_samples} ${t('strategyPerformanceSamples')})`,
              ],
            })),
          ),
    )
  }

  return function StrategyPerformance({ initialSymbol, t }: { initialSymbol: string; t: Translate }) {
    const today = new Date().toISOString().slice(0, 10)
    const [symbol, setSymbol] = react.useState(initialSymbol)
    const [day, setDay] = react.useState(today)
    const [query, setQuery] = react.useState<{ symbol: string; start: number } | null>(null)
    const [result, setResult] = react.useState<TestnetStrategyPerformance | 'loading' | 'error' | null>(null)

    react.useEffect(() => {
      if (query === null) return
      const controller = new AbortController()
      const params = new URLSearchParams({
        performance_symbol: query.symbol,
        start_ms: String(query.start),
        end_ms: String(query.start + DAY_MS),
      })
      void read(`${STRATEGY_CENTER_PATH}?${params}`, controller.signal)
        .then((view) => {
          if (controller.signal.aborted) return
          const data = view.view === 'performance' && view.performance.ok ? view.performance.data : null
          setResult(
            data?.symbol === query.symbol && data.start_ms === query.start && data.end_ms === query.start + DAY_MS
              ? data
              : 'error',
          )
        })
        .catch(() => {
          if (!controller.signal.aborted) setResult('error')
        })
      return () => controller.abort()
    }, [query])

    return h(
      'div',
      null,
      h('h3', null, t('strategyPerformance')),
      h(
        'form',
        {
          className: 'bq-research-form',
          onSubmit: (event: React.FormEvent) => {
            event.preventDefault()
            const start = Date.parse(`${day}T00:00:00Z`)
            if (!Number.isSafeInteger(start) || start <= 0 || day > today || !/^[A-Z0-9]{1,24}USDT$/u.test(symbol))
              return
            setResult('loading')
            setQuery({ symbol, start })
          },
        },
        h(
          'label',
          null,
          t('colSymbol'),
          h('input', {
            required: true,
            value: symbol,
            pattern: '[A-Z0-9]{1,24}USDT',
            onChange: (event: React.ChangeEvent<HTMLInputElement>) => setSymbol(event.target.value.toUpperCase()),
          }),
        ),
        h(
          'label',
          null,
          t('strategyPerformanceDate'),
          h('input', {
            required: true,
            type: 'date',
            max: today,
            value: day,
            onChange: (event: React.ChangeEvent<HTMLInputElement>) => setDay(event.target.value),
          }),
        ),
        h(
          'button',
          { type: 'submit', className: 'bq-button', disabled: result === 'loading' },
          t('strategyPerformanceRead'),
        ),
      ),
      result === null
        ? null
        : typeof result === 'object'
          ? report(result, t)
          : h('p', { role: 'status' }, t(result === 'loading' ? 'strategyPerformanceLoading' : 'strategyUnavailable')),
    )
  }
}
