import type * as React from 'react'
import { labelRef, strategyTable } from './client-strategy-replays.ts'
import type { Translate } from './client-types.js'
import { STRATEGY_CENTER_PATH, type StrategyExecutionView } from './strategy-center-contract.ts'

type Runtime = Pick<typeof React, 'createElement' | 'useState' | 'useEffect'>
type Read = (path: string, signal: AbortSignal) => Promise<StrategyExecutionView>

export function strategyExecutionDetails(react: Runtime, read: Read) {
  const h = react.createElement
  return function StrategyExecutionDetails({ requestId, t }: { requestId: string; t: Translate }) {
    const [open, setOpen] = react.useState(false)
    const [result, setResult] = react.useState<StrategyExecutionView | 'error' | null>(null)

    react.useEffect(() => {
      if (!open) return
      const controller = new AbortController()
      const query = new URLSearchParams({ execution_request: requestId })
      setResult(null)
      void read(`${STRATEGY_CENTER_PATH}?${query}`, controller.signal)
        .then((value) => {
          if (!controller.signal.aborted)
            setResult(value.view === 'execution' && value.request_id === requestId ? value : 'error')
        })
        .catch(() => {
          if (!controller.signal.aborted) setResult('error')
        })
      return () => controller.abort()
    }, [open, requestId])

    const legs = result && result !== 'error' && result.evidence.ok ? result.evidence.data.legs : undefined
    const unknown = t('strategyExecutionUnknown')
    return h(
      'details',
      { onToggle: (event: React.SyntheticEvent<HTMLDetailsElement>) => setOpen(event.currentTarget.open) },
      h('summary', null, t('strategyExecutionDetails')),
      !open
        ? null
        : legs === undefined
          ? h(
              'p',
              { className: 'bq-empty', role: 'status' },
              t(result === null ? 'strategyExecutionLoading' : 'strategyUnavailable'),
            )
          : legs.length === 0
            ? h('p', { className: 'bq-empty' }, t('strategyExecutionUnsettled'))
            : strategyTable(
                h,
                t('strategyExecutionDetails'),
                [
                  'colSymbol',
                  'strategyVersion',
                  'strategyExecutionSide',
                  'strategyExecutionQuantity',
                  'strategyExecutionPrice',
                  'strategyExecutionReference',
                  'strategyExecutionFee',
                  'strategyExecutionSlippage',
                ].map(t),
                legs.map((leg) => ({
                  key: leg.command_id,
                  values: [
                    leg.symbol,
                    labelRef(leg.strategy),
                    t(leg.side === 'buy' ? 'strategyExecutionBuy' : 'strategyExecutionSell'),
                    leg.filled_quantity,
                    leg.average_fill_price,
                    leg.reference_mid_usdt ?? unknown,
                    leg.fee_usdt ?? unknown,
                    leg.slippage_bps ?? unknown,
                  ],
                })),
              ),
    )
  }
}
