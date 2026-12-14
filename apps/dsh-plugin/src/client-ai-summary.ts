import type { chartComponents } from './client-charts.js'
import { fmtPct, fmtPrice, fmtQty, fmtUsd, tone } from './client-format.js'
import type { AiView, Translate } from './client-types.js'

export function aiSummaryComponents(
  React: typeof import('react'),
  Sparkline: ReturnType<typeof chartComponents>['Sparkline'],
) {
  const h = React.createElement

  /** The AI decision card: book, scorecard, and the latest verdict. */
  function AiPanel({ ai, t }: { ai: AiView | null; t: Translate }) {
    if (ai === null || ai === undefined) return h('div', { className: 'bq-empty' }, t('aiNoDecision'))
    const last = ai.lastDecision
    const actionLabel =
      last === null
        ? ''
        : last.action === 'long'
          ? t('aiActionLong')
          : last.action === 'short'
            ? t('aiActionShort')
            : t('aiActionFlat')
    const statusLabel =
      last === null
        ? ''
        : last.status === 'open'
          ? t('aiStatusOpen')
          : last.status === 'closed'
            ? t('aiStatusClosed')
            : last.status === 'flat'
              ? t('aiStatusFlat')
              : t('aiStatusRejected')
    return h(
      'div',
      null,
      h(
        'div',
        { className: 'bq-kv' },
        h(Stat, { label: t('aiEquity'), value: `${fmtUsd(ai.equityUsd)} USDT`, valueClass: '' }),
        h(Stat, { label: t('aiReturn'), value: fmtPct(ai.totalReturnPct), valueClass: tone(ai.totalReturnPct) }),
        h(Stat, {
          label: t('aiHitRate'),
          value: ai.hitRatePct === null ? '—' : `${fmtUsd(ai.hitRatePct, 1)}%`,
          valueClass: '',
        }),
        h(Stat, { label: t('aiBrier'), value: ai.brier === null ? '—' : String(ai.brier), valueClass: '' }),
        h(Stat, { label: t('aiClosed'), value: String(ai.closed), valueClass: '' }),
        h(Stat, {
          label: t('aiLimits'),
          value: `${ai.limits.riskPerTradePct}% · ${ai.limits.maxOpenPositions}`,
          valueClass: '',
        }),
      ),
      h(Sparkline, { curve: ai.curve }),
      last === null
        ? null
        : h(
            'div',
            { className: 'bq-ai-last' },
            h('div', { className: 'bq-meta-label' }, t('aiLast')),
            h(
              'div',
              null,
              h('span', { className: 'bq-meta-value' }, `${last.symbol} · ${actionLabel}`),
              h(
                'span',
                { className: 'bq-meta-label' },
                ` · ${t('aiConfidence')} ${Math.round((last.confidence ?? 0) * 100)}% · ${last.horizonHours}h · ${statusLabel}`,
              ),
            ),
            h('div', { className: 'bq-ai-thesis' }, last.thesis),
            last.result === null || last.result === undefined
              ? null
              : h(
                  'div',
                  { className: `bq-meta-value ${tone(last.result.pnlUsd)}` },
                  `${fmtUsd(last.result.pnlUsd)} USDT · ${fmtPct(last.result.pnlPct)} · ${last.result.reason}`,
                ),
          ),
      (ai.openPositions ?? []).length === 0
        ? h('div', { className: 'bq-empty' }, t('aiNoOpen'))
        : h(
            'table',
            { className: 'bq-table' },
            h(
              'thead',
              null,
              h(
                'tr',
                null,
                h('th', null, t('colSymbol')),
                h('th', { className: 'bq-num' }, t('colQty')),
                h('th', { className: 'bq-num' }, t('colAvg')),
                h('th', { className: 'bq-num' }, t('colMark')),
                h('th', { className: 'bq-num' }, t('colPnl')),
              ),
            ),
            h(
              'tbody',
              null,
              ai.openPositions.map((position) =>
                h(
                  'tr',
                  { key: `${position.symbol}-${position.side}` },
                  h('td', null, position.symbol, h('span', { className: 'bq-meta-label' }, ` ${position.side}`)),
                  h('td', { className: 'bq-num' }, fmtQty(position.qty)),
                  h('td', { className: 'bq-num' }, fmtPrice(position.entryPrice ?? position.avgPrice)),
                  h(
                    'td',
                    { className: 'bq-num' },
                    fmtPrice(position.markPrice ?? position.entryPrice ?? position.avgPrice),
                  ),
                  h(
                    'td',
                    { className: `bq-num ${tone(position.unrealizedPnlUsd)}` },
                    `${fmtUsd(position.unrealizedPnlUsd)} (${fmtPct(position.unrealizedPct ?? 0)})`,
                  ),
                ),
              ),
            ),
          ),
    )
  }

  /** One label/value pair. */
  function Stat({
    label,
    value,
    valueClass,
  }: {
    label: string
    value: import('react').ReactNode
    valueClass?: string
  }) {
    return h(
      'div',
      { className: 'bq-kv-item' },
      h('span', { className: 'bq-meta-label' }, label),
      h('span', { className: `bq-meta-value ${valueClass ?? ''}` }, value),
    )
  }

  return { AiPanel, Stat }
}
